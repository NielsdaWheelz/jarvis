"""The owner journal is local. All archive operations use the private HTTP API."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any
from uuid import UUID

import httpx
from pydantic import Field
from sqlalchemy import or_, select, update
from sqlalchemy.exc import SQLAlchemyError

from jarvis.db import native_attempt
from jarvis.memory_contract import (
    Closed,
    DateInput,
    DateResult,
    MemoryError,
    NoteReceipt,
    OpenInput,
    OpenPage,
    ReadyView,
    SearchInput,
    SearchResult,
    ViewInput,
    ViewPage,
    ZoomInput,
    ZoomResult,
)
from jarvis.memory_publication import (
    BODY_BYTES,
    EVENT_BYTES,
    acknowledge,
    encoded_size,
    pending_publications,
    publication_event,
    submission_id,
)
from jarvis.ownership import Database

LOGGER = logging.getLogger(__name__)
type MemoryReadInput = SearchInput | OpenInput | ViewInput | ZoomInput | DateInput
type MemoryReadResult = SearchResult | OpenPage | ViewPage | ZoomResult | DateResult
type Event = dict[str, Any]


class _EventReceipt(Closed):
    event_id: str
    parts: int = Field(ge=1)


class _IngestReceipt(Closed):
    events: tuple[_EventReceipt, ...]


class _SavedNote(Closed):
    receipt: NoteReceipt
    text_sha256: str


class MemoryService:
    def __init__(
        self,
        *,
        client: httpx.AsyncClient,
        database: Database,
        owner_scope: str,
        owner_archive_key: str,
    ) -> None:
        self._client = client
        self._database = database
        self._scope = owner_scope
        self._stream = owner_archive_key
        self.batch_overhead = encoded_size(self._batch([]))

    async def _request[T: Closed](
        self,
        path: str,
        model: type[T],
        body: dict[str, object] | None = None,
        *,
        remaining: float | None = None,
    ) -> T:
        try:
            response = await self._client.request(
                "GET" if body is None else "POST",
                path,
                json=body,
                timeout=self._client.timeout if remaining is None else remaining,
            )
            if response.status_code == 200:
                return model.model_validate_json(response.content)
            if response.status_code == 404:
                raise MemoryError("not_found")
            if response.is_client_error:
                code = response.json()["error"]["code"]
                if code != "not_found":
                    raise MemoryError(code)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
        raise MemoryError("unavailable")

    async def turn_view(self) -> ReadyView | None:
        await self.publish()
        try:
            return await self._request("/v1/internal/ready-view", ReadyView)
        except MemoryError as error:
            if error.code != "unavailable":
                raise
            return None

    async def _read[T: Closed](
        self, path: str, value: MemoryReadInput, model: type[T], cutoff: int | None
    ) -> T:
        return await self._request(
            "/v1/internal/" + path,
            model,
            {"input": value.model_dump(mode="json"), "cutoff": cutoff},
        )

    async def open(self, value: OpenInput, *, cutoff: int | None) -> OpenPage:
        return await self._read("open", value, OpenPage, cutoff)

    async def read(self, value: MemoryReadInput, *, cutoff: int) -> MemoryReadResult:
        match value:
            case SearchInput():
                return await self._read("search", value, SearchResult, cutoff)
            case OpenInput():
                return await self.open(value, cutoff=cutoff)
            case ViewInput():
                return await self._read("view", value, ViewPage, cutoff)
            case ZoomInput():
                return await self._read("zoom", value, ZoomResult, cutoff)
            case DateInput():
                return await self._read("date", value, DateResult, cutoff)

    async def save_main_note(self, text: str, position: str) -> NoteReceipt:
        return await self._request(
            "/v1/internal/notes",
            NoteReceipt,
            {"submission_id": str(submission_id(position)), "text": text},
        )

    async def lookup_main_note(
        self, position: str, *, remaining: float
    ) -> tuple[NoteReceipt, str] | None:
        try:
            note = await self._request(
                f"/v1/internal/notes/{submission_id(position)}",
                _SavedNote,
                remaining=remaining,
            )
        except MemoryError as exc:
            if exc.code == "not_found":
                return None
            raise
        return note.receipt, note.text_sha256

    def _batch(self, events: Sequence[Event]) -> dict[str, object]:
        return {
            "stream": self._stream,
            "conversation": {"provider": "jarvis"},
            "events": events,
        }

    async def ingest(self, events: Sequence[Event]) -> None:
        receipt = await self._request("/v1/ingest", _IngestReceipt, self._batch(events))
        expected = {item["event_id"] for item in events}
        if (
            not (len(receipt.events) == len(expected) == len(events))
            or {item.event_id for item in receipt.events} != expected
        ):
            raise MemoryError("unavailable")

    async def publish(self) -> None:
        """Flush at most one batch. No database lease crosses the HTTP exchange."""
        try:
            async with self._database.connect() as connection:
                rows = await pending_publications(connection, scope=self._scope)
            events: list[Event] = []
            size = self.batch_overhead
            for row in rows:
                event = publication_event(row)
                event_size = encoded_size(event)
                size += event_size + bool(events)
                if event_size > EVENT_BYTES or (not events and size > BODY_BYTES):
                    raise ValueError("projected event exceeds the ingest limits")
                if size > BODY_BYTES:
                    break
                events.append(event)
            if events:
                await self.ingest(events)
                async with self._database.begin() as connection:
                    await acknowledge(connection, rows[: len(events)])
        except (MemoryError, SQLAlchemyError) as error:
            LOGGER.warning("memory publication pending: error=%s", type(error).__name__)

    async def clear_stock_observations(self, attempt_id: UUID) -> None:
        async with self._database.begin() as connection:
            await connection.execute(
                update(native_attempt)
                .where(native_attempt.c.id == attempt_id)
                .values(stock_observations_pending=False)
            )

    async def recover_stock_observations(self) -> None:
        """A dead writer's pending bit is also the retry record for its gap."""
        try:
            attempts = native_attempt.c
            async with self._database.connect() as connection:
                pending = (
                    await connection.scalars(
                        select(attempts.id)
                        .where(
                            attempts.conversation_id == self._scope,
                            attempts.memory_admitted,
                            attempts.stock_observations_pending,
                            or_(
                                attempts.fenced_at.is_not(None),
                                attempts.product_outcome.is_not(None),
                            ),
                        )
                        .order_by(attempts.attempt_seq)
                    )
                ).all()
            for attempt_id in pending:
                await self.ingest(
                    [
                        {
                            "event_id": f"stock:{attempt_id}:gap",
                            "turn_id": str(attempt_id),
                            "role": "host",
                            "kind": "gap",
                            "text": "",
                            "attributes": {"reason": "unreadable"},
                        }
                    ]
                )
                await self.clear_stock_observations(attempt_id)
        except (MemoryError, SQLAlchemyError) as error:
            LOGGER.warning(
                "stock observation recovery pending: error=%s", type(error).__name__
            )
