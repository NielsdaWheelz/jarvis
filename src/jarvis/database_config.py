"""Database and owner identity settings shared by services and stopped operators."""

from __future__ import annotations

import os
import re
from collections.abc import AsyncIterator, Iterable, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine


def _absolute(path: Path) -> Path:
    if not path.is_absolute():
        raise ValueError("configured path must be absolute")
    return path


def _owner_scope(value: str) -> str:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise ValueError("owner scope must be the stored decimal channel scope")
    return value


def _owner_archive_key(value: str) -> str:
    if not re.fullmatch(r"discord:[1-9][0-9]*:[1-9][0-9]*", value):
        raise ValueError("owner archive key must be exactly discord:<guild>:<channel>")
    return value


# Changing either identity would orphan owner state or republish archived memory.
AbsolutePath = Annotated[Path, AfterValidator(_absolute)]
OwnerScope = Annotated[str, AfterValidator(_owner_scope)]
OwnerArchiveKey = Annotated[str, AfterValidator(_owner_archive_key)]


def environment_fields(
    source: Mapping[str, str], fields: Iterable[str]
) -> dict[str, str]:
    return {
        field: source[key]
        for field in fields
        if (key := "JARVIS_" + field.upper()) in source
    }


class DatabaseSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    database_url: SecretStr = Field(repr=False)

    @asynccontextmanager
    async def open_engine(self, *, memory_reads: int = 0) -> AsyncIterator[AsyncEngine]:
        engine = create_engine(
            self.database_url.get_secret_value(), memory_reads=memory_reads
        )
        try:
            yield engine
        finally:
            await engine.dispose()

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Self:
        source = os.environ if environ is None else environ
        return cls.model_validate(environment_fields(source, cls.model_fields))

    @field_validator("database_url")
    @classmethod
    def _valid_database_url(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw or raw != raw.strip():
            raise ValueError("database URL must be non-empty without edge whitespace")
        return value


class PausedSettings(DatabaseSettings):
    runtime_state_directory: AbsolutePath
    owner_scope: OwnerScope


class MemoryStatusSettings(DatabaseSettings):
    memory_config_path: AbsolutePath
    owner_scope: OwnerScope
    owner_archive_key: OwnerArchiveKey


def normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql+psycopg://"):
        return database_url
    msg = "database URL must use PostgreSQL with psycopg"
    raise ValueError(msg)


def create_engine(database_url: str, *, memory_reads: int = 0) -> AsyncEngine:
    from sqlalchemy.ext.asyncio import create_async_engine

    options: dict[str, Any] = {}
    if memory_reads:
        from universal_memory.policy import READ_STATEMENT_SECONDS

        options = {
            "pool_size": memory_reads,
            "max_overflow": 0,
            "connect_args": {
                "options": "-c default_transaction_read_only=on "
                f"-c statement_timeout={READ_STATEMENT_SECONDS * 1000}"
            },
        }
    return create_async_engine(
        normalize_database_url(database_url),
        pool_pre_ping=True,
        hide_parameters=True,
        **options,
    )
