"""Record the host and owner decisions for a live Google read challenge."""

from datetime import UTC, datetime
from uuid import UUID, uuid5

from sqlalchemy import insert

from jarvis.db import message
from jarvis.ownership import Database, lock_conversation


async def record_workspace_consent(
    database: Database, scope: str, fact: dict[str, object]
) -> None:
    stage_key = str(fact["stage_key"])
    trace = {
        key: fact[key]
        for key in (
            "stage",
            "invocation_id",
            "round",
            "grant_id",
            "product",
            "operation",
            "approval_id",
            "target_key",
            "actor",
            "choice",
        )
        if key in fact
    }
    async with database.begin() as conn:
        await lock_conversation(conn, scope)
        now = datetime.now(UTC)
        await conn.execute(
            insert(message).values(
                id=uuid5(UUID(str(fact["invocation_id"])), stage_key),
                role="host",
                text=f"google approval {fact['stage']} for {fact['operation']}.",
                source="workspace_consent",
                source_conversation_id=scope,
                source_message_id=stage_key,
                created_at=now,
                processed_at=now,
                trace=trace,
            )
        )
