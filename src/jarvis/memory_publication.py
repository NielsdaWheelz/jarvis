"""Read the admitted owner events missing from the canonical archive."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal
from uuid import UUID

if TYPE_CHECKING:
    from psycopg import Connection
    from sqlalchemy.ext.asyncio import AsyncConnection


@dataclass(frozen=True, slots=True)
class Publication:
    kind: Literal["message", "call", "reply"]
    id: UUID


_PENDING = """
WITH candidates AS (
    SELECT 0 AS phase, 'message' AS kind, id, created_at,
           NULL::integer AS attempt_seq, NULL::integer AS ordinal,
           'message:' || id AS event_id
    FROM message
    WHERE memory_admitted AND source_conversation_id = %(scope)s
    UNION ALL
    SELECT part.phase, part.kind, i.id, NULL, a.attempt_seq, i.ordinal,
           'invocation:' || i.id || ':' || part.kind
    FROM native_invocation i JOIN native_attempt a ON a.id = i.attempt_id
    CROSS JOIN (VALUES (1, 'call'), (2, 'reply')) AS part(phase, kind)
    WHERE a.memory_admitted AND a.conversation_id = %(scope)s
      AND (part.kind = 'call' OR i.reply_receipt IS NOT NULL)
), archived AS MATERIALIZED (
    SELECT native_event_id FROM source_record
    WHERE conversation_id = (
        SELECT id FROM source_conversation
        WHERE provider = 'jarvis' AND native_id = %(archive_key)s
    )
), pending AS (
    SELECT c.* FROM candidates c
    WHERE NOT EXISTS (SELECT FROM archived a WHERE a.native_event_id = c.event_id)
)
"""


async def pending_publications(
    connection: AsyncConnection, *, scope: str | None, archive_key: str | None
) -> tuple[Publication, ...]:
    rows = await connection.exec_driver_sql(
        _PENDING + "SELECT kind, id FROM pending "
        "ORDER BY phase, created_at, attempt_seq, ordinal, id",
        {"scope": scope, "archive_key": archive_key},
    )
    return tuple(Publication(kind, identifier) for kind, identifier in rows)


def publication_count(connection: Connection, *, scope: str, archive_key: str) -> int:
    row = connection.execute(
        _PENDING + "SELECT count(*) FROM pending",
        {"scope": scope, "archive_key": archive_key},
    ).fetchone()
    assert row is not None
    return int(row[0])
