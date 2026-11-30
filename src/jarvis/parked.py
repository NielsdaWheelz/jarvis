"""Inspect parked owner inputs and corroborate their stored native attempt."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql.elements import TextClause

from jarvis.database_config import PausedSettings


@dataclass(frozen=True, slots=True)
class ParkedInput:
    id: UUID
    role: str
    source: str
    reason: str | None
    parked_at: datetime
    attempt_id: UUID | None
    claimed_attempt_id: UUID | None
    releasable: bool


def releasable(role: str, state: str | None, wait_reason: str | None) -> bool:
    return role in {"owner", "host"} and (
        state == "pending" or (state == "waiting" and wait_reason == "configuration")
    )


# The watermark must decode as a nonnegative JSON integer below this attempt.
_PARKED = """
FROM message m
LEFT JOIN LATERAL (
 SELECT a.id FROM native_attempt a
 WHERE a.id = CASE WHEN pg_input_is_valid(m.trace->>'native_attempt_id', 'uuid')
                   THEN (m.trace->>'native_attempt_id')::uuid END
 AND a.conversation_id = m.source_conversation_id
 AND a.id::text = m.trace->>'native_attempt_id'
 AND (
     NOT (m.trace ? 'released_through_native_attempt')
     OR (jsonb_typeof(m.trace->'released_through_native_attempt') = 'number'
         AND m.trace->>'released_through_native_attempt' ~ '^[0-9]+$'
         AND m.trace->'released_through_native_attempt' < to_jsonb(a.attempt_seq))
 )
 AND EXISTS (SELECT FROM native_input_delivery d
             WHERE d.attempt_id = a.id AND d.message_id = m.id)
 AND EXISTS (
     SELECT FROM message n
     WHERE n.source_conversation_id = m.source_conversation_id AND n.role = 'assistant'
       AND n.source = 'native_failure' AND n.processed_at = m.processing_parked_at
       AND n.trace->>'native_attempt_id' = m.trace->>'native_attempt_id'
 )
 LIMIT 1
) a ON true
WHERE m.source_conversation_id = :scope AND m.role IN ('owner', 'host')
  AND m.processing_parked_at IS NOT NULL
"""


def held_repair_attempts(scope: str) -> TextClause:
    return text(
        "SELECT a.id " + _PARKED + " AND a.id IS NOT NULL"
        " AND m.trace->>'failure_code' = 'native protocol requires repair'"
    ).bindparams(scope=scope)


async def parked_inputs(
    connection: AsyncConnection, scope: str
) -> tuple[ParkedInput, ...]:
    rows = (
        await connection.execute(
            text(
                """
SELECT m.id, m.role, m.source, m.trace->'failure_code' AS reason,
       m.trace->'native_attempt_id' AS claim, m.processing_parked_at,
       m.request_state, m.wait_reason, a.id AS attempt_id
"""
                + _PARKED
                + " ORDER BY m.processing_parked_at, m.id"
            ),
            {"scope": scope},
        )
    ).mappings()
    inputs: list[ParkedInput] = []
    for row in rows:
        reason = row["reason"]
        claim = row["claim"]
        claimed_attempt_id = None
        if isinstance(claim, str):
            with suppress(ValueError):
                claimed_attempt_id = UUID(claim)
        inputs.append(
            ParkedInput(
                id=row["id"],
                role=row["role"],
                source=row["source"],
                reason=reason if isinstance(reason, str) else None,
                parked_at=row["processing_parked_at"],
                attempt_id=row["attempt_id"],
                claimed_attempt_id=claimed_attempt_id,
                releasable=releasable(
                    row["role"], row["request_state"], row["wait_reason"]
                ),
            )
        )
    return tuple(inputs)


async def list_parked(settings: PausedSettings) -> str:
    async with settings.open_engine() as engine, engine.begin() as connection:
        await connection.execute(
            text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        )
        inputs = await parked_inputs(connection, settings.owner_scope)

    if not inputs:
        return "no parked requests"

    groups: dict[tuple[datetime, UUID | None, UUID | None], list[ParkedInput]] = {}
    for item in inputs:
        # Uncorroborated and inspection-only rows stand alone.
        singleton = None if item.attempt_id and item.releasable else item.id
        groups.setdefault((item.parked_at, item.attempt_id, singleton), []).append(item)

    blocks: list[str] = []
    for (parked_at, attempt_id, _), members in groups.items():
        if attempt_id is not None:
            provenance = f"attempt {attempt_id}"
        elif (claim := members[0].claimed_attempt_id) is not None:
            provenance = f"claims attempt {claim} (unverified)"
        else:
            provenance = "attempt provenance unverified"
        lines = [f"{parked_at.isoformat()} · {provenance}"]
        for item in members:
            reason = (
                json.dumps(item.reason, ensure_ascii=False)
                if item.reason is not None
                else "reason unavailable"
            )
            lines.append(f"  {item.id} {item.role}/{item.source} · {reason}")
        if members[0].releasable:
            identifiers = " ".join(str(item.id) for item in members)
            lines.append(f"  jarvis release-parked {identifiers}")
        else:
            lines.append("  inspection only · release requires a live parked request")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def list_command() -> int:
    logger = logging.getLogger("jarvis.cli")
    try:
        print(asyncio.run(list_parked(PausedSettings.from_env())))
        return 0
    except (SQLAlchemyError, ValueError, OSError, RuntimeError) as exc:
        logger.error("Jarvis command failed: type=%s", type(exc).__name__)
        return 1
    except KeyboardInterrupt:
        logger.info("Jarvis stopped by operator signal")
        return 130
