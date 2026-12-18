"""Project one ordered batch from the owner journal. Only receipts advance it."""

import json
from collections.abc import Sequence
from itertools import groupby
from operator import itemgetter
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import RowMapping, text, update
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.db import message, native_invocation
from jarvis.input_framing import archive_message_text
from jarvis.library_contract import REFERENCE_ONLY

EVENT_BYTES, BODY_BYTES, BATCH_EVENTS = 8 * 1024**2, 16 * 1024**2, 64

_PENDING = """
WITH pending AS (
    SELECT 0 AS phase, 'message' AS kind, id, created_at,
           NULL AS attempt_seq, NULL AS ordinal
    FROM message
    WHERE memory_admitted AND NOT memory_published AND source_conversation_id = :scope
    UNION ALL
    SELECT part.phase, part.kind, i.id, NULL, a.attempt_seq, i.ordinal
    FROM native_invocation i JOIN native_attempt a ON a.id = i.attempt_id
    CROSS JOIN (SELECT 1 AS phase, 'call' AS kind UNION ALL SELECT 2, 'reply') part
    WHERE a.memory_admitted AND a.conversation_id = :scope
      AND ((part.kind = 'call' AND i.memory_publish_state = 'pending')
        OR (part.kind = 'reply' AND i.memory_publish_state != 'reply'
            AND i.reply_receipt IS NOT NULL))
)
SELECT p.kind, p.id, p.created_at, m.role, m.text, m.trace, m.home, i.tool_id,
       i.attempt_id, i.proposal, i.validation, i.reply_receipt, i.reply_recorded_at
FROM pending p
LEFT JOIN message m ON p.phase = 0 AND m.id = p.id
LEFT JOIN native_invocation i ON p.phase != 0 AND i.id = p.id
ORDER BY p.phase, p.created_at, p.attempt_seq, p.ordinal, p.id
LIMIT :limit
"""


def event_text(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def encoded_size(value: object) -> int:
    """Count the compact UTF-8 JSON bytes sent by HTTPX."""
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


def submission_id(position: str) -> UUID:
    return uuid5(NAMESPACE_URL, "urn:jarvis:main-memory-save-note:" + position)


def _references(tool: str, payload: dict[str, Any]) -> dict[str, object]:
    """Keep distinct selectors and returned identities, never recalled content."""
    found: dict[tuple[str, str | int], None] = {}

    def add(key: str, value: Any) -> None:
        if key == "episode_id" and type(value) is int:
            found[key, value] = None
        elif key in {"id", "event_ref", "topic_id"} and isinstance(value, str):
            # SQL aliases can label arbitrary text as an id.
            try:
                found[key, str(UUID(value))] = None
            except ValueError:
                pass

    for row in payload.get("rows", ()):
        for key, value in zip(payload["columns"], row, strict=True):
            if key in {"record_id", "topic_id", "episode_id", "event_ref"}:
                add("id" if key == "record_id" else key, value)

    for identifier in payload.get("ids") or ():
        add("id", identifier)
    add("id", payload.get("around"))
    add("event_ref", payload.get("event"))
    for key in ("topic_id", "episode_id"):
        add(key, payload.get(key))
    for group, key in (
        ("topics", "topic_id"),
        ("children", "topic_id"),
        ("episodes", "episode_id"),
    ):
        for item in payload.get(group, ()):
            add(key, item[key])

    def event(item: dict[str, Any]) -> None:
        add("id", item.get("id"))
        add("event_ref", item.get("event_ref"))

    if tool in {"memory.open", "memory.save_note"}:
        event(payload)
    for item in (*payload.get("records", ()), *payload.get("events", ())):
        event(item)
    for window in (payload.get("window"), *payload.get("recent_exchanges", ())):
        if window:
            event(window["anchor"])
            for item in (*window.get("preceding", ()), *window.get("following", ())):
                event(item)
    return {
        "tool_name": tool,
        "references": [{key: value} for key, value in list(found)[:100]],
        "omitted_reference_count": max(0, len(found) - 100),
    }


def publication_event(row: RowMapping) -> dict[str, Any]:
    event = _project_event(row)
    excess = encoded_size(event) - EVENT_BYTES
    if excess > 0:
        # Each removed UTF-8 byte frees at least one byte in the JSON string.
        marker = " [truncated]"
        body = event["text"].encode()
        keep = max(0, len(body) - excess - len(marker))
        event["text"] = body[:keep].decode("utf-8", errors="ignore") + marker
    return event


def _project_event(row: RowMapping) -> dict[str, Any]:
    if row["kind"] == "message":
        return {
            "event_id": f"message:{row['id']}",
            "role": row["role"],
            "kind": "text",
            "text": archive_message_text(
                row["text"], row["trace"], row["id"], row["home"]
            ),
            "attributes": {},
            "occurred_at": row["created_at"].isoformat(),
        }

    call = row["kind"] == "call"
    tool = row["tool_id"]
    attributes: dict[str, object]
    if tool.startswith("memory.") or tool == "receipt.read" or tool in REFERENCE_ONLY:
        kind, body = "memory_reference", ""
        payload: dict[str, Any] = {}
        if tool.startswith("memory.") and row["validation"] == "accepted":
            if call:
                payload = row["proposal"]["arguments"]
            elif row["reply_receipt"]["success"]:
                reply = json.loads(row["reply_receipt"]["wire_text"])
                payload = reply.get("result", reply)["value"]
        attributes = _references(tool, payload)
        if tool == "memory.save_note":
            attributes["submission_id"] = str(
                submission_id(f"native-invocation:{row['id']}")
            )
    else:
        attributes = {"native_call_id": str(row["id"])}
        if call:
            kind = "tool_call"
            attributes["tool_name"] = tool
            body = event_text(
                {
                    "arguments": row["proposal"]["arguments"],
                    "validation": row["validation"],
                }
            )
        else:
            kind, body = "tool_result", row["reply_receipt"]["wire_text"]
            attributes.update(outcome="unknown", omitted_characters=0)
    return {
        "event_id": f"invocation:{row['id']}:{row['kind']}",
        "turn_id": str(row["attempt_id"]),
        "role": "assistant" if call else "tool",
        "kind": kind,
        "text": body,
        "attributes": attributes,
        "occurred_at": None if call else row["reply_recorded_at"].isoformat(),
    }


async def pending_publications(
    connection: AsyncConnection, *, scope: str
) -> Sequence[RowMapping]:
    result = await connection.execute(
        text(_PENDING).columns(
            id=message.c.id.type,
            created_at=message.c.created_at.type,
            trace=message.c.trace.type,
            home=message.c.home.type,
            attempt_id=native_invocation.c.attempt_id.type,
            proposal=native_invocation.c.proposal.type,
            reply_receipt=native_invocation.c.reply_receipt.type,
            reply_recorded_at=native_invocation.c.reply_recorded_at.type,
        ),
        {"scope": scope, "limit": BATCH_EVENTS},
    )
    return result.mappings().all()


async def acknowledge(connection: AsyncConnection, rows: Sequence[RowMapping]) -> None:
    for phase, group in groupby(rows, itemgetter("kind")):
        ids = [row["id"] for row in group]
        if phase == "message":
            await connection.execute(
                update(message)
                .where(message.c.id.in_(ids))
                .values(memory_published=True)
            )
        else:
            # An older call acknowledgement can arrive after a concurrent reply.
            await connection.execute(
                update(native_invocation)
                .where(
                    native_invocation.c.id.in_(ids),
                    native_invocation.c.memory_publish_state != "reply",
                )
                .values(memory_publish_state=phase)
            )
