"""Top-level host settings."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from datetime import time
from pathlib import Path
from typing import Annotated, Final, Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    Field,
    Json,
    SecretStr,
    field_validator,
)
from universal_memory.policy import EMBEDDING_DIMENSIONS

from jarvis.agent_tools import NativeResearchGrant
from jarvis.codex_config import CodexHostConfig
from jarvis.config import ConfigurationError
from jarvis.database_config import (
    AbsolutePath,
    DatabaseSettings,
    OwnerScope,
    PausedSettings,
    environment_fields,
)
from jarvis.nexus_work import nexus_origin

EMBEDDING_MODEL: Final[Literal["text-embedding-3-small"]] = "text-embedding-3-small"
EMBEDDING_DIMENSION: Final[Literal[1536]] = EMBEDDING_DIMENSIONS


def _owner_archive_key(value: str) -> str:
    if not re.fullmatch(r"discord:[1-9][0-9]*:[1-9][0-9]*", value):
        raise ValueError("owner archive key must be exactly discord:<guild>:<channel>")
    return value


# Immutable installation identities. Changing either would orphan stored owner
# state or republish archived memory; the notice destination is separate.
OwnerArchiveKey = Annotated[str, AfterValidator(_owner_archive_key)]
MEMORY_SOCKET_PATH = Path("/run/jarvis-memory/internal.sock")
HOME_SOCKET_PATH = Path("/run/jarvis-home/http.sock")
OWNER_GMAIL_DIRECTORY = Path("/var/lib/jarvis-owner-gmail")


class SharedMemorySettings(DatabaseSettings):
    memory_config_path: AbsolutePath
    memory_socket_path: AbsolutePath = MEMORY_SOCKET_PATH


class MemoryServerSettings(SharedMemorySettings):
    memory_http_port: int = Field(default=8768, ge=1, le=65535)


class MemoryStatusSettings(DatabaseSettings):
    memory_config_path: AbsolutePath
    owner_scope: OwnerScope
    owner_archive_key: OwnerArchiveKey


class NativeStateSettings(PausedSettings):
    codex_host_config_path: AbsolutePath


class CutoverSettings(NativeStateSettings):
    file_scratch_directory: AbsolutePath


class IsolatedRoleSettings(SharedMemorySettings):
    owner_timezone: str = Field(min_length=1, max_length=255)
    memory_nightly_time: time = time(3)
    codex_host_config_path: AbsolutePath
    runtime_state_directory: AbsolutePath
    file_scratch_directory: AbsolutePath

    @staticmethod
    def _check_retired_profile(source: Mapping[str, str]) -> None:
        if "JARVIS_CODEX_PROFILE_KEY" in source:
            raise ConfigurationError(
                "remove JARVIS_CODEX_PROFILE_KEY; the release owns route selection"
            )

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Self:
        source = os.environ if environ is None else environ
        cls._check_retired_profile(source)
        return super().from_env(source)

    @property
    def codex_host_config(self) -> CodexHostConfig:
        return CodexHostConfig.load(self.codex_host_config_path)

    @field_validator("memory_nightly_time")
    @classmethod
    def _nightly_time(cls, value: time) -> time:
        if value.tzinfo is not None or value.second or value.microsecond:
            raise ValueError("nightly time must be a local hour and minute")
        return value

    @field_validator("owner_timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(
                "owner timezone must be an installed IANA timezone"
            ) from exc
        return value


class MemoryJobSettings(IsolatedRoleSettings):
    owner_scope: OwnerScope
    owner_archive_key: OwnerArchiveKey


def embedding_key_from_env(environ: Mapping[str, str] | None = None) -> SecretStr:
    source = os.environ if environ is None else environ
    if source.get("JARVIS_EMBEDDING_MODEL") != EMBEDDING_MODEL or source.get(
        "JARVIS_EMBEDDING_DIMENSION"
    ) != str(EMBEDDING_DIMENSION):
        raise ConfigurationError(
            "embedding settings must match the qualified model and dimension"
        )
    key = source.get("JARVIS_EMBEDDING_OPENAI_API_KEY")
    if not key or key.strip() != key:
        raise ConfigurationError("invalid embedding credential")
    return SecretStr(key)


class Settings(MemoryJobSettings):
    """Assistant runtime configuration."""

    fcm_project: str | None = Field(
        default=None, pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$"
    )
    home_socket_path: AbsolutePath = HOME_SOCKET_PATH
    agent_cli_path: Path
    agent_state_directory: Path
    native_research_grant: Json[NativeResearchGrant] | None = None
    workspace_project_id: str | None = Field(
        default=None, pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$"
    )
    google_oauth_state_path: Path = Path(
        "/var/lib/jarvis/connectors/google-oauth-state.json"
    )
    owner_gmail_state_directory: AbsolutePath = OWNER_GMAIL_DIRECTORY
    google_oauth_client_id: SecretStr = Field(default=SecretStr(""), repr=False)
    google_oauth_client_secret: SecretStr = Field(default=SecretStr(""), repr=False)
    connector_encryption_key_version: str = Field(
        default="v1", min_length=1, max_length=32
    )
    connector_encryption_secret: SecretStr = Field(default=SecretStr(""), repr=False)
    nexus_origin: Annotated[str, AfterValidator(nexus_origin)]
    nexus_work_token: SecretStr = Field(repr=False)
    nexus_library_token: SecretStr = Field(repr=False)
    nexus_library_account_id: UUID
    nexus_library_tier: Literal["read", "curate"]
    nexus_storage_origin: str | None = None
    maps_api_key: SecretStr = Field(repr=False)
    brave_api_key: SecretStr = Field(repr=False)
    delivery_batch_size: int = Field(default=20, ge=1, le=100)

    @field_validator(
        "maps_api_key",
        "brave_api_key",
        "nexus_work_token",
        "nexus_library_token",
    )
    @classmethod
    def _nonempty_secret(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw or raw != raw.strip():
            raise ValueError("secret setting must be non-empty without edge whitespace")
        return value

    @field_validator("connector_encryption_key_version")
    @classmethod
    def _nonempty_text(cls, value: str) -> str:
        if not value.strip() or value != value.strip():
            raise ValueError("setting must be non-empty without edge whitespace")
        return value

    @field_validator(
        "agent_cli_path",
        "agent_state_directory",
        "google_oauth_state_path",
    )
    @classmethod
    def _absolute_runtime_directory(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("runtime-state directory must be absolute")
        return value

    @property
    def host_secrets(self) -> tuple[str, ...]:
        values = (
            self.database_url.get_secret_value(),
            self.google_oauth_client_id.get_secret_value(),
            self.google_oauth_client_secret.get_secret_value(),
            self.connector_encryption_secret.get_secret_value(),
            self.maps_api_key.get_secret_value(),
            self.brave_api_key.get_secret_value(),
            self.nexus_work_token.get_secret_value(),
            self.nexus_library_token.get_secret_value(),
        )
        return tuple(dict.fromkeys(value for value in values if value))

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Self:
        source = os.environ if environ is None else environ
        cls._check_retired_profile(source)
        if "JARVIS_DREAM_INTERVAL_SECONDS" in source:
            raise ConfigurationError(
                "dream intervals are retired; configure JARVIS_MEMORY_NIGHTLY_TIME"
            )
        if "JARVIS_CODEX_MODEL" in source:
            raise ConfigurationError(
                "remove JARVIS_CODEX_MODEL; the release manifest selects each role"
            )
        if "JARVIS_CODEX_STATE_ROOT" in source:
            raise ConfigurationError(
                "private Codex state is retired; configure the host mapping"
            )
        if "JARVIS_MAXIMUM_PROCESSING_ATTEMPTS" in source:
            raise ConfigurationError(
                "JARVIS_MAXIMUM_PROCESSING_ATTEMPTS is fixed by the Slice 1 kernel"
            )

        fields = cls.model_fields.keys() - {
            "fcm_project",
            "owner_gmail_state_directory",
        }
        workspace = {
            "google_oauth_state_path",
            "google_oauth_client_id",
            "google_oauth_client_secret",
            "connector_encryption_key_version",
            "connector_encryption_secret",
        }
        project = source.get("JARVIS_WORKSPACE_PROJECT_ID") or None
        if project is None:
            fields -= workspace
        values: dict[str, object] = dict(environment_fields(source, fields))
        values["workspace_project_id"] = project
        values["fcm_project"] = source.get("JARVIS_FCM_PROJECT_ID")
        values.setdefault("file_scratch_directory", "/var/cache/jarvis/files")
        try:
            if project and not all(values.get(field) for field in workspace):
                raise ValueError("enabled workspace requires its connector settings")
            if "JARVIS_MEMORY_NIGHTLY_TIME" in source:
                values["memory_nightly_time"] = time.fromisoformat(
                    source["JARVIS_MEMORY_NIGHTLY_TIME"]
                )
            if "JARVIS_DELIVERY_BATCH_SIZE" in source:
                values["delivery_batch_size"] = int(
                    source["JARVIS_DELIVERY_BATCH_SIZE"]
                )
            return cls.model_validate(values)
        except ValueError:
            pass
        # Validation errors can retain every submitted setting, including secrets.
        raise ConfigurationError("invalid Jarvis configuration")


__all__ = [
    "EMBEDDING_DIMENSION",
    "EMBEDDING_MODEL",
    "Settings",
]
