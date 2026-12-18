"""Bound a native attempt's stock observations without blocking its callbacks."""

import asyncio
import hashlib
import logging
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, UUID, uuid5

from llm_tools import canonical_json_bytes
from provider_runtime.agent_runtime import AgentToolUse, thaw_json_value
from pydantic import JsonValue
from sqlalchemy.exc import SQLAlchemyError

from jarvis.memory_contract import MemoryError
from jarvis.memory_publication import (
    BATCH_EVENTS,
    BODY_BYTES,
    EVENT_BYTES,
    encoded_size,
    event_text,
)
from jarvis.memory_service import Event, MemoryService

LOGGER = logging.getLogger(__name__)


def stock_observation_events(attempt: UUID, event: AgentToolUse) -> list[Event]:
    stock = event.stock
    if stock is None:
        raise ValueError("expected a typed stock observation")
    phase = "call" if event.phase == "started" else "result"
    turn = str(attempt)
    call_id = str(
        uuid5(NAMESPACE_URL, f"urn:jarvis:stock-call:{turn}:{event.tool_call_id}")
    )
    carrier = f"stock:{turn}:{call_id}:{phase}"
    timestamp = stock.occurred_at_ms
    occurred_at = (
        datetime.fromtimestamp(timestamp / 1000, UTC).isoformat()
        if timestamp is not None and 0 <= timestamp < 253402300799999
        else None
    )
    records: list[Event] = []
    if stock.unsupported:
        records.append(
            {
                "event_id": carrier,
                "turn_id": turn,
                "role": "host",
                "kind": "gap",
                "text": "",
                "attributes": {"reason": "unsupported"},
            }
        )
    elif stock.delivery_id is None:
        attributes: dict[str, object] = {"native_call_id": call_id}
        if phase == "call":
            attributes["tool_name"] = event.name
        else:
            attributes.update(
                outcome="ok" if event.succeeded else "error", omitted_characters=0
            )
            if stock.shell_output is not None:
                attributes["source_output"] = {
                    "state": stock.shell_output,
                    "omitted_characters": stock.upstream_omitted_characters,
                }
                attributes["exit_code"] = stock.exit_code
        payload = thaw_json_value(event.payload)
        body = (
            payload or ""
            if stock.shell_output is not None and isinstance(payload, str | None)
            else event_text(payload)
        )
        records.append(
            {
                "event_id": carrier,
                "turn_id": turn,
                "occurred_at": occurred_at,
                "role": "assistant" if phase == "call" else "tool",
                "kind": "tool_" + phase,
                "text": body,
                "attributes": attributes,
            }
        )
    for ordinal, (sender, text) in enumerate(stock.reports):
        address: JsonValue = [stock.delivery_id or carrier, "peer", sender, ordinal]
        digest = hashlib.sha256(canonical_json_bytes(address)).hexdigest()
        delivery = {
            "kind": "report",
            "carrier_event_id": stock.delivery_id or carrier,
            "sender_id": sender,
            "ordinal": ordinal,
            "delivery_id": stock.delivery_id,
            "call_id": call_id if stock.delivery_id is None else None,
        }
        records.append(
            {
                "event_id": f"stock:{turn}:utterance:{digest}",
                "turn_id": turn,
                "occurred_at": occurred_at,
                "role": "peer",
                "kind": "text",
                "text": text,
                "attributes": {"delivery": delivery},
            }
        )
    return records


class StockObservationWriter:
    def __init__(self, memory: MemoryService, attempt: UUID) -> None:
        self._memory, self._attempt = memory, attempt
        self._queue: asyncio.Queue[Event | None] = asyncio.Queue()
        self._bytes = memory.batch_overhead
        self._lost = False
        self._task = asyncio.create_task(self._drain())

    def offer(self, event: AgentToolUse) -> None:
        records = stock_observation_events(self._attempt, event)
        count = self._queue.qsize()
        if count + len(records) > BATCH_EVENTS:
            self._lost = True
            return
        size = self._bytes
        for index, record in enumerate(records, count):
            event_size = encoded_size(record)
            size += event_size + bool(index)
            if event_size > EVENT_BYTES or size > BODY_BYTES:
                self._lost = True
                return
        self._bytes = size
        for record in records:
            self._queue.put_nowait(record)

    async def _drain(self) -> None:
        while True:
            item = await self._queue.get()
            batch: list[Event] = []
            while item is not None:
                batch.append(item)
                if self._queue.empty():
                    break
                item = self._queue.get_nowait()
            self._bytes = self._memory.batch_overhead
            if batch:
                await self._memory.ingest(batch)
            if item is None:
                return

    async def close(self, deadline: float, *, incomplete: bool) -> None:
        self._queue.put_nowait(None)
        try:
            async with asyncio.timeout_at(deadline):
                await self._task
            # Only a fully acknowledged suffix can clear the pending bit directly.
            # Recovery emits a gap for every other settled or fenced attempt.
            if not (incomplete or self._lost):
                await self._memory.clear_stock_observations(self._attempt)
        except (MemoryError, SQLAlchemyError, TimeoutError) as error:
            LOGGER.warning(
                "stock observation recovery pending: attempt=%s error=%s",
                self._attempt,
                type(error).__name__,
            )
