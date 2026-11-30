"""Retire obsolete Google retries while preserving their original effects."""

from asyncio import to_thread
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from jarvis.event_tools import POLL_SECONDS
from jarvis.ownership import Database, lock_conversation
from jarvis.workspace_enrollment import WorkspaceEnrollment


async def retire_workspace_retries(
    database: Database, scope: str, enrollment: Callable[[], WorkspaceEnrollment | None]
) -> None:
    async with database.begin() as conn:
        await lock_conversation(conn, scope)
        parked = await conn.scalar(
            text("""
                WITH retired AS (
                    UPDATE message SET request_state='completed', wait_reason=NULL,
                        processed_at=coalesce(processed_at, now()),
                        native_retry_after=NULL, processing_parked_at=NULL,
                        trace=trace || '{"retired_workspace_retry": true}'
                    WHERE source_conversation_id=:scope AND role='host'
                      AND source='workspace_retry'
                      AND request_state IN ('pending', 'waiting')
                )
                SELECT EXISTS (
                    SELECT FROM event_cursor WHERE enabled AND next_poll_at IS NULL
                    AND error->>'code'='ConsentRequired' AND progress ? 'grant_id'
                )
            """),
            {"scope": scope},
        )
        if (
            not parked
            or (grant := await to_thread(enrollment)) is None
            or grant.pending_label_id is None
        ):
            return
        await conn.execute(
            text("""
                UPDATE event_cursor SET next_poll_at=:next_poll
                WHERE account_id=:account AND progress->>'grant_id'=:grant
                  AND progress->>'label_id'=:label AND enabled AND next_poll_at IS NULL
                  AND error->>'code'='ConsentRequired'
            """),
            {
                "account": grant.account,
                "grant": str(grant.grant_id),
                "label": grant.pending_label_id,
                "next_poll": datetime.now(UTC) + timedelta(seconds=POLL_SECONDS),
            },
        )
