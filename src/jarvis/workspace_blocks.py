"""Retire obsolete Google retries while preserving their original effects."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, update

from jarvis.db import event_cursor, message
from jarvis.event_tools import POLL_SECONDS
from jarvis.ownership import Database, lock_conversation
from jarvis.workspace_enrollment import WorkspaceEnrollment


async def retire_workspace_retries(
    database: Database, scope: str, enrollment: WorkspaceEnrollment | None
) -> None:
    # Old blocker and consent rows are immutable history in the new viewer. Only an
    # already queued host-generated retry could otherwise enter a fresh main turn.
    async with database.begin() as conn:
        await lock_conversation(conn, scope)
        await conn.execute(
            update(message)
            .where(
                message.c.source_conversation_id == scope,
                message.c.role == "host",
                message.c.source == "workspace_retry",
                message.c.request_state.in_(("pending", "waiting")),
            )
            .values(
                request_state="completed",
                wait_reason=None,
                processed_at=func.coalesce(message.c.processed_at, func.now()),
                native_retry_after=None,
                processing_parked_at=None,
                trace=message.c.trace.op("||")({"retired_workspace_retry": True}),
            )
        )
        if enrollment is None or enrollment.pending_label_id is None:
            return
        # The old consent form stopped this cursor indefinitely. Schedule the
        # next ordinary poll, preserving any ready or entered label acknowledgement.
        await conn.execute(
            update(event_cursor)
            .where(
                event_cursor.c.account_id == enrollment.account,
                event_cursor.c.progress["grant_id"].as_string()
                == str(enrollment.grant_id),
                event_cursor.c.progress["label_id"].as_string()
                == enrollment.pending_label_id,
                event_cursor.c.enabled,
                event_cursor.c.next_poll_at.is_(None),
                event_cursor.c.error["code"].as_string() == "ConsentRequired",
            )
            .values(next_poll_at=datetime.now(UTC) + timedelta(seconds=POLL_SECONDS))
        )
