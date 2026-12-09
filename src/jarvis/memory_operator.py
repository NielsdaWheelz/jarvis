"""Read one archive snapshot or repair a named failure under its writer fence."""

from __future__ import annotations

from psycopg import Connection, connect
from psycopg.rows import dict_row
from universal_memory.nexus_registration import REGISTRATION_ROW, registration_from_row
from universal_memory.operator import (
    archive_status,
    resolve_capture,
    retry_capture,
    retry_compression,
)
from universal_memory.policy import READ_STATEMENT_SECONDS, MemoryError

from jarvis.config import StartupDefect
from jarvis.database_config import (
    DatabaseSettings,
    MemoryStatusSettings,
    normalize_database_url,
)
from jarvis.memory_publication import publication_count
from jarvis.ownership import DEPLOYMENT_LOCK_KEY, MEMORY_LOCK_KEY, lock_repair


def _connect(settings: DatabaseSettings) -> Connection:
    return connect(
        normalize_database_url(settings.database_url.get_secret_value()).replace(
            "postgresql+psycopg://", "postgresql://", 1
        )
    )


def memory_status(settings: MemoryStatusSettings) -> dict[str, object]:
    from jarvis.memory_config import MEMORY_IDENTITIES, MemoryConfig

    config = MemoryConfig.load(settings.memory_config_path)
    with _connect(settings) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        # Compiling this interactive inventory costs more than executing it.
        connection.execute(
            "SELECT set_config('statement_timeout', %s, true), "
            "set_config('jit', 'off', true)",
            (f"{READ_STATEMENT_SECONDS}s",),
        )
        declared = {(lane.machine, lane.account): lane for lane in config.lanes}
        registration = None
        if config.nexus_client is not None:
            with connection.cursor(row_factory=dict_row) as cursor:
                row = cursor.execute(
                    REGISTRATION_ROW, {"owner": str(config.nexus_client.owner_user_id)}
                ).fetchone()
            if row is not None:
                registration = registration_from_row(row).model_dump(mode="json")
        status = archive_status(connection)
        backlog = publication_count(
            connection,
            scope=settings.owner_scope,
            archive_key=settings.owner_archive_key,
        )
    return {
        "memory": status,
        "publication_backlog": backlog,
        "declaration_sha256": config.declaration_sha256,
        "nexus_client": {
            "declared": config.nexus_client is not None,
            "admit": config.nexus_admitted_owner is not None,
            "connect": config.nexus_client is not None and config.nexus_client.connect,
            "capture": config.nexus_client is not None and config.nexus_client.capture,
            "registration": registration,
            "processors": list(config.processors.nexus_model_processors),
        },
        "lanes": [
            {
                "machine": machine,
                "account": account,
                "declared": (machine, account) in declared,
                "admit": (machine, account) in config.admitted_lanes,
                "connect": (machine, account) in declared
                and declared[machine, account].connect,
            }
            for machine, account in sorted(MEMORY_IDENTITIES)
        ],
    }


def retry_memory(
    settings: DatabaseSettings, conversation: str | None, *, work_id: int | None = None
) -> None:
    with _connect(settings) as connection:
        if conversation is None:
            if work_id is None or work_id < 1:
                raise MemoryError("invalid_input")
            lock_repair(connection, DEPLOYMENT_LOCK_KEY)
            if not retry_compression(connection, work_id):
                raise MemoryError("invalid_input")
            return

        identifier, provider = resolve_capture(connection, conversation)
        lock_repair(
            connection, DEPLOYMENT_LOCK_KEY if provider == "jarvis" else MEMORY_LOCK_KEY
        )
        expected_role = "jarvis_runtime" if provider == "jarvis" else "jarvis_memory"
        if connection.execute("SELECT current_user").fetchone() != (expected_role,):
            raise StartupDefect("capture retry requires the source writer role")
        if resolve_capture(connection, conversation) != (identifier, provider):
            raise MemoryError("source_conflict")
        retry_capture(connection, identifier)
