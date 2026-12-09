"""Host admission, canonical publication and the one shared embedding boundary."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, cast
from uuid import NAMESPACE_URL, UUID, uuid5

from llm_tools import canonical_json_bytes
from pydantic import ValidationError
from sqlalchemy import func, literal, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql.elements import ColumnElement
from universal_memory import (
    MemoryError,
    MemoryStore,
    NexusSubmission,
    NoteProducer,
    Submission,
    memory_reference_attributes,
    tree,
)
from universal_memory.policy import (
    BATCH_EVENTS,
    BODY_BYTES,
    EMBEDDING_BATCH_SIZE,
    READ_STATEMENT_SECONDS,
    SEARCH_STARTS,
    SEARCH_WINDOW_SECONDS,
    encoded_size,
)
from universal_memory.schema import source_conversation, source_record
from universal_memory.store import EmbeddingCandidate, EmbeddingKey
from universal_memory.types import (
    Conversation,
    DateInput,
    DateResult,
    Event,
    Lane,
    NoteReceipt,
    OpenInput,
    OpenPage,
    PairSearchInput,
    PairSearchResult,
    SearchInput,
    SearchResult,
    ViewInput,
    ViewPage,
    ZoomInput,
    ZoomResult,
    normalize_event,
)

from jarvis.db import message, native_attempt, native_invocation
from jarvis.embeddings import (
    EmbeddingBusy,
    EmbeddingFailure,
    EmbeddingUse,
    MemoryEmbedder,
)
from jarvis.input_framing import archive_message_text
from jarvis.library_contract import REFERENCE_ONLY
from jarvis.memory_publication import Publication, pending_publications
from jarvis.memory_rpc import (
    MemoryRequestStopped,
    MemoryRPC,
    MemoryServiceError,
)
from jarvis.ownership import Database, DeploymentOwnershipDefect, memory_is_admitted
from jarvis.settings import EMBEDDING_MODEL
from jarvis.tool_results import memory_result_size

LOGGER = logging.getLogger(__name__)
INDEX_INTERVAL_SECONDS = 60

type MemoryReadInput = SearchInput | OpenInput | ViewInput | ZoomInput | DateInput
type MemoryReadResult = SearchResult | OpenPage | ViewPage | ZoomResult | DateResult


async def _until_stopped[T](
    operation: Coroutine[Any, Any, T], stop: Callable[[], Awaitable[object]] | None
) -> T:
    if stop is None:
        return await operation
    stopped = asyncio.ensure_future(stop())
    work = asyncio.create_task(operation)
    try:
        await asyncio.wait((stopped, work), return_when=asyncio.FIRST_COMPLETED)
        if stopped.done():
            stopped.result()
            raise MemoryRequestStopped
        return work.result()
    finally:
        work.cancel()
        stopped.cancel()
        await asyncio.gather(work, stopped, return_exceptions=True)


async def _finish_archive_sql[T](operation: Coroutine[Any, Any, T]) -> T:
    task = asyncio.create_task(operation)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        # Cancelling a live SQLAlchemy query invalidates the owner connection.
        # PostgreSQL's transaction-local bounds end this work safely.
        await asyncio.gather(task, return_exceptions=True)
        raise


class ArchiveIdentityDefect(RuntimeError):
    """The configured archive key differs from the stored canonical archive."""


class MemoryService:
    def __init__(
        self,
        *,
        library: MemoryStore,
        database: Database,
        embedder: MemoryEmbedder | None = None,
        remote: MemoryRPC | None = None,
        owner_available: Callable[[], Awaitable[bool]] | None = None,
        admitted_lanes: frozenset[tuple[str, str]],
        owner_scope: str | None = None,
        owner_archive_key: str | None = None,
        nexus_admitted_owner: UUID | None = None,
    ) -> None:
        if embedder is not None and remote is not None:
            raise ValueError("memory inference must have one owner")
        if (owner_scope is None) != (owner_archive_key is None):
            raise ValueError("canonical projection requires both owner identities")
        self.library, self.database = library, database
        self._embedder, self._remote = embedder, remote
        self._node_batch_width = EMBEDDING_BATCH_SIZE
        self._owner_available = owner_available
        self.admitted_lanes = admitted_lanes
        self.jarvis_admitted = ("devbox", "jarvis") in admitted_lanes
        # The archive key stays the historical Discord identity so canonical
        # memory is never republished under a new conversation.
        self.native_id = owner_archive_key
        self.owner_scope = owner_scope
        self.nexus_admitted_owner = nexus_admitted_owner
        self._search_starts: deque[float] = deque()

    async def _require_owner(self) -> None:
        try:
            if self._owner_available is not None:
                if not await self._owner_available():
                    raise MemoryServiceError("rate_limited")
                return
            async with self.database.connect() as connection:
                await connection.execute(select(literal(1)))
        except (DeploymentOwnershipDefect, SQLAlchemyError):
            raise MemoryServiceError("unavailable") from None

    async def read(
        self, value: MemoryReadInput, *, cutoff: int | None, grant: str = "owner"
    ) -> MemoryReadResult:
        match value:
            case SearchInput():
                return await self.search(value, cutoff=cutoff)
            case OpenInput():
                return await self.library.open(value, cutoff=cutoff)
            case ViewInput():
                return await self.library.view(value.cursor, cutoff=cutoff, grant=grant)
            case ZoomInput():
                return await self.library.zoom(value.node, cutoff=cutoff, grant=grant)
            case DateInput():
                return await self.library.date(
                    value.position, cutoff=cutoff, generation=value.generation
                )

    async def search(
        self,
        value: SearchInput,
        *,
        cutoff: int | None = None,
        stop: Callable[[], Awaitable[object]] | None = None,
    ) -> SearchResult:
        try:
            if self._embedder is not None:
                self._embedder.require_idle()
            await self._require_owner()
            if self._remote is not None:
                if cutoff is None:
                    raise MemoryServiceError("invalid_input")
                return await self._remote.search(value, cutoff=cutoff)
            return await _until_stopped(self._local_search(value, cutoff), stop)
        except EmbeddingBusy as error:
            LOGGER.info("memory search refused: reason=%s_slot", error.owner)
            raise MemoryServiceError("rate_limited") from None

    async def _local_search(
        self, value: SearchInput, cutoff: int | None
    ) -> SearchResult:
        if cutoff is not None:
            try:
                async with asyncio.timeout(READ_STATEMENT_SECONDS):
                    admitted = await self.library.cutoff()
            except (MemoryError, TimeoutError):
                raise MemoryServiceError("unavailable") from None
            if type(cutoff) is not int or not 0 <= cutoff <= admitted:
                raise MemoryServiceError("invalid_input")
        now = time.monotonic()
        while (
            self._search_starts
            and now - self._search_starts[0] >= SEARCH_WINDOW_SECONDS
        ):
            self._search_starts.popleft()
        if len(self._search_starts) >= SEARCH_STARTS:
            LOGGER.info("memory search refused: reason=search_rate_limit")
            raise MemoryServiceError("rate_limited")
        # Charge an entered search even if its requester disconnects. Slot
        # contention returns synchronously before the provider attempt.
        self._search_starts.append(now)
        try:
            vector = await self._query_vector(value.query, use="search")
        except EmbeddingBusy:
            self._search_starts.pop()
            raise
        except MemoryServiceError as error:
            if not error.actual_attempts:
                self._search_starts.pop()
            raise
        try:
            return await self.library.search(value, vector, cutoff=cutoff)
        except (MemoryError, SQLAlchemyError):
            raise MemoryServiceError("unavailable", actual_attempts=1) from None

    async def search_pair(
        self,
        work_id: int,
        claim: UUID,
        value: PairSearchInput,
        *,
        stop: Callable[[], Awaitable[object]] | None = None,
    ) -> PairSearchResult:
        await self._require_owner()
        if self._remote is not None:
            return await self._remote.search_pair(work_id, claim, value)
        try:
            return await _until_stopped(
                self._local_pair_search(work_id, claim, value), stop
            )
        except EmbeddingBusy:
            raise MemoryServiceError("rate_limited") from None

    async def _local_pair_search(
        self, work_id: int, claim: UUID, value: PairSearchInput
    ) -> PairSearchResult:
        vector = await self._query_vector(value.query, use="index")

        async def search() -> PairSearchResult:
            async with self._archive_transaction(bounded=True) as connection:
                return await tree.search_pair(
                    connection,
                    work_id,
                    claim,
                    value,
                    vector,
                    model=EMBEDDING_MODEL,
                    result_size=memory_result_size,
                )

        try:
            return await _finish_archive_sql(search())
        except (DeploymentOwnershipDefect, MemoryError, SQLAlchemyError):
            raise MemoryServiceError("unavailable", actual_attempts=1) from None

    async def _query_vector(
        self, query: str, *, use: EmbeddingUse
    ) -> tuple[float, ...]:
        if self._embedder is None:
            raise MemoryServiceError("unavailable")
        try:
            vectors = await self._embedder.embed((query,), use=use)
        except EmbeddingFailure as error:
            LOGGER.info(
                "memory search embedding failed: reason=%s attempts=%d",
                error.reason,
                error.actual_attempts,
            )
            raise MemoryServiceError(
                "unavailable", actual_attempts=error.actual_attempts
            ) from None
        if len(vectors) != 1:
            raise MemoryServiceError("unavailable", actual_attempts=1)
        return vectors[0]

    async def index_batch(
        self,
        rows: Sequence[EmbeddingCandidate],
        *,
        stop: asyncio.Event | None = None,
    ) -> int:
        """Commit one eligible batch through the current fenced writer."""
        if not rows:
            return 0
        references = tuple(row.reference for row in rows)
        if len({(ref.store, ref.id) for ref in references}) != len(references):
            raise EmbeddingFailure("invalid_input", actual_attempts=0)
        if self._embedder is None:
            raise EmbeddingFailure("invalid_input", actual_attempts=0)
        if stop is not None and stop.is_set():
            raise MemoryRequestStopped
        try:
            await self._require_owner()
        except MemoryServiceError:
            raise EmbeddingFailure("database_unavailable", actual_attempts=0) from None

        embedder = self._embedder

        async def infer() -> tuple[tuple[float, ...], ...]:
            if stop is not None and stop.is_set():
                raise MemoryRequestStopped
            return await embedder.embed(tuple(row.text for row in rows), use="index")

        vectors = await _until_stopped(infer(), None if stop is None else stop.wait)
        if len(vectors) != len(references):
            raise EmbeddingFailure("invalid_vector_reply", actual_attempts=1)
        try:
            # Wait for the existing writer lock without cancelling its connection.
            # Work that has entered this transaction settles before shutdown.
            async with self.database.begin() as connection:
                if stop is not None and stop.is_set():
                    raise MemoryRequestStopped
                return await self.library.write_embeddings(
                    connection, tuple(zip(references, vectors, strict=True))
                )
        except MemoryError as error:
            raise EmbeddingFailure(
                "invalid_vector_reply"
                if error.code == "invalid_input"
                else "database_unavailable",
                actual_attempts=1,
            ) from None
        except (DeploymentOwnershipDefect, SQLAlchemyError):
            raise EmbeddingFailure("database_unavailable", actual_attempts=1) from None

    async def index_node_batch(
        self, *, cutoff: int | None = None, stop: asyncio.Event | None = None
    ) -> bool:
        """Index graph nodes using the shared search and archive embedding slot."""
        if self._embedder is None:
            raise EmbeddingFailure("invalid_input", actual_attempts=0)
        await self._require_owner()
        if stop is not None and stop.is_set():
            raise MemoryRequestStopped
        self._embedder.require_idle()
        async with self.database.begin() as connection:
            batch = await tree.next_node_embeddings(
                connection,
                self._node_batch_width,
                cutoff=cutoff,
                model=EMBEDDING_MODEL,
                reusable_model=EMBEDDING_MODEL,
            )
        tasks = batch.tasks
        if not tasks:
            return bool(batch.reused)
        try:
            vectors = await _until_stopped(
                self._embedder.embed(tuple(task.text for task in tasks), use="index"),
                None if stop is None else stop.wait,
            )
            if len(vectors) != len(tasks):
                raise EmbeddingFailure("invalid_vector_reply", actual_attempts=1)
        except (EmbeddingFailure, EmbeddingBusy) as error:
            code = error.reason if isinstance(error, EmbeddingFailure) else "slot_busy"
            isolate = code in {
                "context_overflow",
                "invalid_input",
                "invalid_vector_reply",
                "unclassified_provider_error",
            }
            if isolate and len(tasks) > 1:
                self._node_batch_width = max(1, len(tasks) // 2)
            await self._require_owner()
            async with self.database.begin() as connection:
                await tree.defer_node_embeddings(
                    connection,
                    tasks,
                    code,
                    defer_seconds=INDEX_INTERVAL_SECONDS,
                    charge=isolate and len(tasks) == 1,
                )
            LOGGER.warning(
                "pairing embedding deferred reason=%s count=%d", code, len(tasks)
            )
            # An isolated failure advances this scan past the deferred batch.
            return isolate or bool(batch.reused)
        await self._require_owner()
        async with self.database.begin() as connection:
            if stop is not None and stop.is_set():
                raise MemoryRequestStopped
            await tree.complete_node_embeddings(connection, tasks, vectors)
        self._node_batch_width = min(EMBEDDING_BATCH_SIZE, 2 * self._node_batch_width)
        return True

    async def run_indexer(self, stop: asyncio.Event) -> None:
        """Run one provider dispatch per sweep, including while Jarvis is stopped."""
        after: EmbeddingKey | None = None
        through: EmbeddingKey | None = None
        isolated: set[EmbeddingKey] = set()
        width = EMBEDDING_BATCH_SIZE
        while not stop.is_set():
            try:
                written = 0
                rows = await self.library.embedding_candidates(
                    width, after=after, through=through
                )
                if not rows and after is not None:
                    after = through = None
                    rows = await self.library.embedding_candidates(width)
                for index, row in enumerate(rows):
                    if row.key in isolated:
                        # Finish the healthy prefix first. Revisit this row alone.
                        rows = rows[:index] if index else rows[:1]
                        break
                try:
                    written = await self.index_batch(rows, stop=stop)
                except EmbeddingBusy as error:
                    LOGGER.info("memory index refused: reason=%s_slot", error.owner)
                except EmbeddingFailure as error:
                    LOGGER.warning(
                        "memory index failed: reason=%s attempts=%d refs=%s",
                        error.reason,
                        error.actual_attempts,
                        [(row.key[1], str(row.key[2])) for row in rows],
                    )
                    if error.reason in (
                        "context_overflow",
                        "unclassified_provider_error",
                        "invalid_vector_reply",
                    ):
                        if len(rows) > 1:
                            width = len(rows) // 2
                        elif rows:
                            if through is None:
                                through = await self.library.last_pending_embedding()
                            after = rows[0].key
                            isolated.add(after)
                            width = EMBEDDING_BATCH_SIZE
                else:
                    if written:
                        LOGGER.info("memory index committed: records=%d", written)
                        if after is not None:
                            after = rows[-1].key
                        for row in rows:
                            if row.key in isolated:
                                LOGGER.info(
                                    "memory index recovered: ref=%s/%s",
                                    row.key[1],
                                    row.key[2],
                                )
                                isolated.remove(row.key)
                        width = EMBEDDING_BATCH_SIZE
                if await self.index_node_batch(stop=stop) or written:
                    await asyncio.sleep(0)
                    continue
            except MemoryRequestStopped:
                return
            except EmbeddingBusy as error:
                LOGGER.info("pairing index refused: reason=%s_slot", error.owner)
            except (MemoryError, SQLAlchemyError, MemoryServiceError):
                LOGGER.warning(
                    "memory index failed: reason=database_unavailable attempts=0"
                )
            try:
                await asyncio.wait_for(stop.wait(), INDEX_INTERVAL_SECONDS)
            except TimeoutError:
                pass

    async def save_note(self, text: str, submission: NoteProducer) -> NoteReceipt:
        admitted = (
            submission.owner_user_id == self.nexus_admitted_owner
            if isinstance(submission, NexusSubmission)
            else (submission.machine, submission.account) in self.admitted_lanes
        )
        if not admitted:
            raise MemoryServiceError("forbidden")
        async with self.database.begin() as connection:
            return await self.library.append_note(connection, text, submission)

    @staticmethod
    def main_submission(position: str) -> Submission:
        return Submission(
            kind="native",
            machine="devbox",
            account="jarvis",
            provider="jarvis",
            submission_id=uuid5(
                NAMESPACE_URL, "urn:jarvis:main-memory-save-note:" + position
            ),
            native_conversation_id=None,
        )

    async def save_main_note(self, text: str, position: str) -> NoteReceipt:
        return await self.save_note(text, self.main_submission(position))

    async def pending_publication(
        self, *, best_effort: bool = False
    ) -> tuple[Publication, ...]:
        """Freeze eligible canonical identities, including late callback replies."""
        async with self._archive_transaction(bounded=best_effort) as connection:
            return await pending_publications(
                connection, scope=self.owner_scope, archive_key=self.native_id
            )

    async def publish(self) -> None:
        """Projection follows canonical commit; its failure cannot replace a receipt."""
        try:
            await self.project_pending(best_effort=True)
        except (MemoryError, SQLAlchemyError, ValidationError) as error:
            LOGGER.warning("memory publication pending: error=%s", type(error).__name__)

    async def append_stock_observations(
        self, owner_epoch: str, attempt_id: UUID, events: tuple[Event, ...]
    ) -> None:
        async def append() -> None:
            async with self._archive_transaction(bounded=True) as connection:
                if not (
                    self.jarvis_admitted
                    and memory_is_admitted(connection)
                    and await connection.scalar(
                        select(native_attempt.c.id).where(
                            *self._pending_stock(attempt_id, owner_epoch)
                        )
                    )
                ):
                    raise MemoryError("unavailable")
                await self.library.append_main_observations(
                    connection, await self._stock_archive_id(connection), events
                )

        await _finish_archive_sql(append())

    async def finish_stock_observations(
        self, owner_epoch: str, attempt_id: UUID, *, incomplete: bool
    ) -> None:
        if not self.jarvis_admitted:
            return

        async def finish() -> None:
            async with self._archive_transaction(bounded=True) as connection:
                if not memory_is_admitted(connection):
                    return
                criteria = self._pending_stock(attempt_id, owner_epoch)
                progress = (
                    await connection.execute(
                        select(
                            native_attempt.c.fenced_at, native_attempt.c.terminal_at
                        ).where(*criteria)
                    )
                ).one_or_none()
                if progress is None:
                    return
                if incomplete or (progress.fenced_at and progress.terminal_at):
                    event_id = f"stock:{attempt_id}:gap"
                    gap = normalize_event(
                        {
                            "native_event_id": event_id,
                            "native_digest": hashlib.sha256(
                                event_id.encode()
                            ).hexdigest(),
                            "turn_id": str(attempt_id),
                            "role": "host",
                            "kind": "gap",
                            "text": "",
                            "attributes": {"reason": "unreadable"},
                        }
                    )
                    await self.library.append_main_observations(
                        connection, await self._stock_archive_id(connection), (gap,)
                    )
                await connection.execute(
                    update(native_attempt)
                    .where(*criteria)
                    .values(stock_observations_pending=False)
                )

        await _finish_archive_sql(finish())

    async def recover_stock_observations(self) -> None:
        """Close abandoned observation suffixes after native fencing and settlement."""
        if not self.jarvis_admitted:
            return
        try:
            async with self.database.connect() as connection:
                if not memory_is_admitted(connection):
                    return
                pending = (
                    await connection.execute(
                        select(native_attempt.c.id, native_attempt.c.owner_epoch)
                        .where(
                            native_attempt.c.conversation_id == self.owner_scope,
                            native_attempt.c.memory_admitted,
                            native_attempt.c.stock_observations_pending,
                            or_(
                                native_attempt.c.fenced_at.is_not(None),
                                native_attempt.c.product_outcome.is_not(None),
                            ),
                        )
                        .order_by(native_attempt.c.attempt_seq)
                    )
                ).all()
            for attempt_id, owner_epoch in pending:
                await self.finish_stock_observations(
                    owner_epoch, attempt_id, incomplete=True
                )
        except (MemoryError, SQLAlchemyError, TimeoutError) as error:
            LOGGER.warning(
                "stock observation recovery pending: error=%s", type(error).__name__
            )

    @asynccontextmanager
    async def _archive_transaction(
        self, *, bounded: bool
    ) -> AsyncIterator[AsyncConnection]:
        # Main shares the deployment's fenced writer. Bound archive contention
        # before it can hold that connection past native settlement.
        async with self.database.begin() as connection:
            if bounded:
                timeout = f"{READ_STATEMENT_SECONDS * 1000}ms"
                await connection.execute(
                    select(
                        func.set_config("lock_timeout", timeout, True),
                        func.set_config("statement_timeout", timeout, True),
                    )
                )
            yield connection

    def _pending_stock(
        self, attempt_id: UUID, owner_epoch: str
    ) -> tuple[ColumnElement[bool], ...]:
        return (
            native_attempt.c.id == attempt_id,
            native_attempt.c.conversation_id == self.owner_scope,
            native_attempt.c.owner_epoch == owner_epoch,
            native_attempt.c.memory_admitted,
            native_attempt.c.stock_observations_pending,
        )

    async def _stock_archive_id(self, connection: AsyncConnection) -> UUID:
        identifier = await connection.scalar(
            select(source_conversation.c.id).where(
                source_conversation.c.provider == "jarvis",
                source_conversation.c.native_id == self.native_id,
            )
        )
        if identifier is None:
            raise MemoryError("unavailable")
        return cast(UUID, identifier)

    async def project_pending(
        self,
        pending: tuple[Publication, ...] | None = None,
        *,
        best_effort: bool = False,
    ) -> int:
        if not self.jarvis_admitted or self.native_id is None:
            return 0
        if pending is None:
            pending = await self.pending_publication(best_effort=best_effort)
        if not pending:
            return 0
        lane = Lane(machine="devbox", account="jarvis", provider="jarvis")
        start = 0
        while start < len(pending):
            async with self._archive_transaction(bounded=best_effort) as connection:
                now = datetime.now(UTC)
                await self.library.activate_lane(connection, lane, (), now)
                # One owner has one canonical archive. A different stored key means
                # a mistyped setting; registering it would republish the corpus.
                if await connection.scalar(
                    select(literal(1))
                    .where(
                        source_conversation.c.provider == "jarvis",
                        source_conversation.c.native_id != self.native_id,
                    )
                    .limit(1)
                ):
                    raise ArchiveIdentityDefect(
                        "configured owner archive key differs from the stored archive"
                    )
                receipts = await self.library.sync_conversations(
                    connection,
                    lane,
                    (Conversation(native_id=self.native_id),),
                    now,
                    False,
                )
                receipt = receipts[0]
                batch = pending[start : start + BATCH_EVENTS]
                event_ids = tuple(
                    f"message:{original.id}"
                    if original.kind == "message"
                    else f"invocation:{original.id}:{original.kind}"
                    for original in batch
                )
                archived = set(
                    (
                        await connection.execute(
                            select(source_record.c.native_event_id).where(
                                source_record.c.conversation_id == receipt.id,
                                source_record.c.native_event_id.in_(event_ids),
                            )
                        )
                    ).scalars()
                )
                events: list[Event] = []
                body_size = 2  # Opening and closing array brackets.
                consumed = 0
                for original, event_id in zip(batch, event_ids, strict=True):
                    if event_id in archived:
                        consumed += 1
                        continue
                    if original.kind == "message":
                        statement = select(
                            message.c.text,
                            message.c.trace,
                            message.c.home,
                            message.c.role,
                            message.c.source,
                            message.c.source_conversation_id,
                            message.c.created_at,
                        ).where(message.c.id == original.id)
                        row = (await connection.execute(statement)).mappings().one()
                        text = archive_message_text(
                            row["text"], row["trace"], original.id, row["home"]
                        )
                        data = {
                            "id": event_id,
                            "role": row["role"],
                            "text": text,
                            "source": row["source"],
                            "conversation": row["source_conversation_id"],
                            "created_at": row["created_at"].isoformat(),
                        }
                        event = normalize_event(
                            {
                                "native_event_id": data["id"],
                                "native_digest": hashlib.sha256(
                                    canonical_json_bytes(data)
                                ).hexdigest(),
                                "role": row["role"],
                                "kind": "text",
                                "text": text,
                                "attributes": {"secret_omissions": 0},
                                "occurred_at": row["created_at"],
                            }
                        )
                    else:
                        call = original.kind == "call"
                        columns = native_invocation.c
                        phase_fields = (
                            (columns.proposal, columns.validation)
                            if call
                            else (columns.reply_receipt, columns.reply_recorded_at)
                        )
                        statement = select(
                            columns.attempt_id,
                            columns.tool_id,
                            columns.native_call_id,
                            *phase_fields,
                        ).where(columns.id == original.id)
                        row = (await connection.execute(statement)).mappings().one()
                        payload = (
                            {
                                "arguments": row["proposal"]["arguments"],
                                "validation": row["validation"],
                            }
                            if call
                            else row["reply_receipt"]["wire_text"]
                        )
                        data = {
                            "id": event_id,
                            "tool": row["tool_id"],
                            "payload": payload,
                            "native_call_id": row["native_call_id"],
                        }
                        kind = "tool_call" if call else "tool_result"
                        attributes: dict[str, object] = {
                            "native_call_id": row["native_call_id"],
                            "secret_omissions": 0,
                        }
                        if call:
                            attributes["tool_name"] = row["tool_id"]
                        else:
                            attributes.update(outcome="unknown", omitted_characters=0)
                        text = (
                            canonical_json_bytes(payload).decode()
                            if call
                            else cast(str, payload)
                        )
                        if (
                            row["tool_id"] == "receipt.read"
                            or row["tool_id"] in REFERENCE_ONLY
                        ):
                            kind, text = "memory_reference", ""
                            attributes = cast(
                                dict[str, object],
                                memory_reference_attributes(row["tool_id"], None),
                            )
                        elif str(row["tool_id"]).startswith("memory."):
                            kind = "memory_reference"
                            references = payload
                            if not call:
                                try:
                                    references = json.loads(cast(str, payload))
                                except ValueError:
                                    references = None
                            attributes = cast(
                                dict[str, object],
                                memory_reference_attributes(row["tool_id"], references),
                            )
                            if row["tool_id"] == "memory.save_note":
                                attributes["submission_id"] = str(
                                    self.main_submission(
                                        "native-invocation:" + str(original.id)
                                    ).submission_id
                                )
                            text = ""
                        event = normalize_event(
                            {
                                "native_event_id": data["id"],
                                "native_digest": hashlib.sha256(
                                    canonical_json_bytes(data)
                                ).hexdigest(),
                                "turn_id": str(row["attempt_id"]),
                                "role": "assistant" if call else "tool",
                                "kind": kind,
                                "text": text,
                                "attributes": attributes,
                                "occurred_at": row["reply_recorded_at"]
                                if not call
                                else None,
                            }
                        )
                    event_size = encoded_size(event.model_dump(mode="json"))
                    body_size += event_size + (1 if events else 0)
                    if body_size > BODY_BYTES:
                        if not events:
                            raise MemoryError("event_too_large")
                        break
                    events.append(event)
                    consumed += 1
                if events:
                    await self.library.append_main_events(
                        connection, receipt.id, events
                    )
                start += consumed
        return len(pending)
