"""Read the archive status or retry a named failure under its writer lease."""

from __future__ import annotations

from typing import get_args
from uuid import UUID

from sqlalchemy import select, text
from universal_memory import MemoryError, MemoryStore
from universal_memory.policy import bounded_text
from universal_memory.schema import source_conversation
from universal_memory.types import Provider

from jarvis.config import StartupDefect
from jarvis.database_config import DatabaseSettings
from jarvis.ownership import DEPLOYMENT_LOCK_KEY, MEMORY_LOCK_KEY, deployment_ownership
from jarvis.settings import MemoryStatusSettings


async def memory_status(settings: MemoryStatusSettings) -> dict[str, object]:
    from jarvis.db import ASSISTANT_MEMORY_READS
    from jarvis.memory_config import MEMORY_IDENTITIES, MemoryConfig
    from jarvis.memory_publication import publication_count

    config = MemoryConfig.load(settings.memory_config_path)
    async with settings.open_engine(memory_reads=ASSISTANT_MEMORY_READS) as engine:
        library = MemoryStore(engine)
        declared = {(lane.machine, lane.account): lane for lane in config.lanes}
        registration = None
        if config.nexus_client is not None:
            async with engine.connect() as connection:
                state = await library.nexus_capture_state(
                    connection, config.nexus_client.owner_user_id
                )
            if state.registration is not None:
                registration = state.registration.model_dump(mode="json")
        status = await library.status()
        async with engine.begin() as connection:
            backlog = await publication_count(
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
                "connect": config.nexus_client is not None
                and config.nexus_client.connect,
                "capture": config.nexus_client is not None
                and config.nexus_client.capture,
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


async def retry_memory(
    settings: DatabaseSettings, conversation: str | None, *, work_id: int | None = None
) -> None:
    async with settings.open_engine() as engine:
        if conversation is None:
            if work_id is None or work_id < 1:
                raise MemoryError("invalid_input")
            async with (
                deployment_ownership(engine) as database,
                database.begin() as connection,
            ):
                if not await MemoryStore.retry_compression(connection, work_id):
                    raise MemoryError("invalid_input")
            return
        try:
            selector = source_conversation.c.id == UUID(conversation)
        except ValueError:
            provider, separator, native_id = conversation.partition(":")
            if not separator or provider not in get_args(Provider.__value__):
                raise MemoryError("invalid_input") from None
            bounded_text(native_id, 256)
            selector = (source_conversation.c.provider == provider) & (
                source_conversation.c.native_id == native_id
            )
        query = (
            select(source_conversation.c.id, source_conversation.c.provider)
            .where(selector)
            .limit(2)
        )
        async with engine.connect() as connection:
            matches = (await connection.execute(query)).all()
        if not matches:
            raise MemoryError("not_found")
        if len(matches) > 1:
            raise MemoryError("ambiguous_source_use_uuid")
        identifier, provider = matches[0]
        key = DEPLOYMENT_LOCK_KEY if provider == "jarvis" else MEMORY_LOCK_KEY
        async with (
            deployment_ownership(engine, lock_key=key) as database,
            database.begin() as connection,
        ):
            expected_role = (
                "jarvis_runtime" if provider == "jarvis" else "jarvis_memory"
            )
            if await connection.scalar(text("SELECT current_user")) != expected_role:
                raise StartupDefect("capture retry requires the source writer role")
            if (await connection.execute(query)).all() != matches:
                raise MemoryError("source_conflict")
            await MemoryStore.retry_capture(connection, identifier)
