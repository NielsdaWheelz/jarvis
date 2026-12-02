from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, fields
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast
from uuid import UUID, uuid4, uuid5

from llm_tools import canonical_json_bytes
from sqlalchemy import (
    Column,
    ColumnElement,
    RowMapping,
    Select,
    Text,
    case,
    func,
    insert,
    literal,
    select,
    update,
)
from sqlalchemy import cast as sql_cast
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.db import (
    action,
    active_native_attempt,
    agy_chat_turn,
    control_sequence,
    message,
    native_attempt,
    native_input_delivery,
    native_invocation,
    owner_chat_route,
    workspace_approval,
)
from jarvis.home_notices import enqueue_notice
from jarvis.home_pages import DEFAULT_EXPORT
from jarvis.home_refs import HOME_REF_ADAPTER, DriveFileRef, TodoRef
from jarvis.ownership import Database, lock_conversation, memory_is_admitted
from jarvis.parked import releasable

if TYPE_CHECKING:
    from jarvis.attachments import WebUpload
    from jarvis.workspace_host import WorkspaceHost

MessageRole = Literal["owner", "assistant", "host"]
OwnerControl = Literal["pause", "resume"]
ChatRoute = Literal["main", "antigravity_personal"]
UNPUBLISHED_REPLY_SOURCE = "native_reply_unpublished"

# A capacity refusal retains its origin but only explicit pins steer admission.
native_retry_pin = case(
    (
        message.c.trace["native_retry"]["selection"].as_string() == "pinned",
        message.c.trace["native_retry"]["route"].as_string(),
    )
)


def current_native_retry() -> ColumnElement[bool]:
    from jarvis.codex_config import NATIVE_ROUTES
    from jarvis.native_protocol import NATIVE_REQUEST_SCHEMA

    retry = message.c.trace["native_retry"]
    return (
        retry["selection"].as_string().in_(("fresh", "pinned"))
        & retry["route"].as_string().in_(NATIVE_ROUTES)
        & select(native_attempt.c.id)
        .where(
            sql_cast(native_attempt.c.id, Text) == retry["attempt_id"].as_string(),
            native_attempt.c.conversation_id == message.c.source_conversation_id,
            native_attempt.c.fenced_at.is_not(None),
            native_attempt.c.request["schema_version"].as_string()
            == NATIVE_REQUEST_SCHEMA,
            native_attempt.c.request["route"].as_string() == retry["route"].as_string(),
            select(native_input_delivery.c.attempt_id)
            .where(
                native_input_delivery.c.attempt_id == native_attempt.c.id,
                native_input_delivery.c.message_id == message.c.id,
                native_input_delivery.c.was_waking,
                native_input_delivery.c.state != "rejected",
            )
            .correlate(message, native_attempt)
            .exists(),
        )
        .correlate(message)
        .exists()
    )


MAX_TRACE_BYTES = 16_384


class PersistenceDefect(RuntimeError):
    """Canonical message state is missing or internally inconsistent."""


class IngressUnavailable(RuntimeError):
    """The owner listener is starting or shutting down."""


class SubmissionConflict(ValueError):
    """A submission id was reused for a different owner message."""


class InvalidReference(ValueError):
    """The submitted reference is unavailable in this owner conversation."""


@dataclass(frozen=True, slots=True)
class StoredMessage:
    id: UUID
    role: MessageRole
    text: str
    source: str
    source_conversation_id: str
    source_message_id: str | None
    created_at: datetime
    parent_request_id: UUID | None
    processed_at: datetime | None
    processing_attempts: int
    processing_parked_at: datetime | None
    memory_admitted: bool
    trace: dict[str, object]
    request_state: str | None
    wait_reason: str | None
    control_kind: str | None
    home: dict[str, object] | None = None
    native_retry_after: datetime | None = None
    route_owner: ChatRoute = "main"


# Control targets stay in postgres when returning an application message.
_STORED_COLUMNS = tuple(message.c[field.name] for field in fields(StoredMessage))


def native_retry_evidence(trace: dict[str, object]) -> dict[str, object]:
    retry = trace.get("native_retry")
    return cast(dict[str, object], retry) if isinstance(retry, dict) else {}


@dataclass(frozen=True, slots=True)
class InboundInsert:
    message: StoredMessage
    inserted: bool


def native_fault_retry_used(row: RowMapping) -> bool:
    return row["native_retry_after"] is not None and (
        native_retry_evidence(row["trace"]).get("fault_retry_used") is not False
    )


async def queue_native_retry(
    connection: AsyncConnection,
    row: RowMapping,
    *,
    attempt_id: str,
    route: str,
    selection: Literal["fresh", "pinned"],
    reason: str,
    fault_retry_used: bool,
    retry_at: datetime,
) -> None:
    retry: dict[str, object] = {
        "attempt_id": attempt_id,
        "route": route,
        "selection": selection,
        "reason": reason,
        "fault_retry_used": fault_retry_used,
    }
    trace = {**row["trace"], "native_retry": retry}
    if reason == "context_window_exceeded":
        trace["native_context_retry"] = True
    await connection.execute(
        update(message)
        .where(message.c.id == row["id"])
        .values(
            request_state="pending",
            wait_reason=None,
            native_retry_after=retry_at,
            trace=trace,
        )
    )


async def append_waking_input(
    connection: AsyncConnection,
    *,
    role: Literal["owner", "host"],
    text: str,
    source: str,
    source_conversation_id: str,
    source_message_id: str,
    created_at: datetime,
    parent_request_id: UUID | None = None,
    action_id: UUID | None = None,
    message_id: UUID | None = None,
    home: dict[str, object] | None = None,
    attachment_manifest: tuple[dict[str, object], ...] = (),
    route_owner: ChatRoute = "main",
) -> InboundInsert:
    """Append one source fact within the producer's existing transaction."""
    if role not in {"owner", "host"}:
        raise ValueError("waking input must be owner or host")
    if attachment_manifest:
        if role != "owner" or source != "web":
            raise ValueError("upload manifests require owner web input")
    else:
        _nonempty(text, "message text")
    _nonempty(source, "message source")
    _nonempty(source_conversation_id, "source conversation id")
    _nonempty(source_message_id, "source message id")
    _aware(created_at, "message created_at")
    await lock_conversation(connection, source_conversation_id)
    if parent_request_id is not None:
        parent = (
            (
                await connection.execute(
                    select(*_STORED_COLUMNS).where(message.c.id == parent_request_id)
                )
            )
            .mappings()
            .one_or_none()
        )
        if (
            parent is None
            or parent["role"] not in {"owner", "host"}
            or parent["control_kind"] is not None
            or parent["source_conversation_id"] != source_conversation_id
        ):
            raise PersistenceDefect("event parent is not a waking conversation input")
    if source == "action" or action_id is not None:
        origin = await connection.scalar(
            select(action.c.origin_message_id).where(action.c.id == action_id)
        )
        if (
            role != "host"
            or source != "action"
            or origin is None
            or origin != parent_request_id
        ):
            raise PersistenceDefect("action event must name its original request")
    trace: dict[str, object] = {"observed_at": datetime.now(UTC).isoformat()}
    if action_id is not None:
        trace["action_id"] = str(action_id)
    if attachment_manifest:
        trace["attachment_manifest"] = list(attachment_manifest)
    row = (
        (
            await connection.execute(
                postgresql_insert(message)
                .values(
                    id=message_id or uuid4(),
                    role=role,
                    home=home,
                    text=text,
                    source=source,
                    source_conversation_id=source_conversation_id,
                    source_message_id=source_message_id,
                    route_owner=route_owner,
                    created_at=created_at,
                    parent_request_id=parent_request_id,
                    request_state="pending",
                    memory_admitted=memory_is_admitted(connection),
                    trace=trace,
                )
                .on_conflict_do_nothing(constraint="uq_message_source_identity")
                .returning(*_STORED_COLUMNS)
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is not None:
        return InboundInsert(_stored_message(row), inserted=True)
    row = (
        (
            await connection.execute(
                select(*_STORED_COLUMNS).where(
                    message.c.source == source,
                    message.c.source_message_id == source_message_id,
                )
            )
        )
        .mappings()
        .one()
    )
    stored = _stored_message(row)
    if (
        stored.role,
        stored.text,
        stored.source_conversation_id,
        stored.created_at,
        stored.parent_request_id,
        stored.trace.get("action_id"),
    ) != (
        role,
        text,
        source_conversation_id,
        created_at,
        parent_request_id,
        str(action_id) if action_id is not None else None,
    ):
        raise PersistenceDefect(
            "source identity was reused for different message content"
        )
    return InboundInsert(stored, inserted=False)


waking_input_identity = (
    message.c.role.in_(("owner", "host")) & message.c.control_kind.is_(None)
).label("waking_input_identity")
live_waking_input = (
    waking_input_identity
    & message.c.request_state.in_(("pending", "waiting"))
    & message.c.processing_parked_at.is_(None)
).label("live_waking_input")


def latest_control(scope: str):
    return (
        select(message.c.control_kind)
        .where(
            message.c.source_conversation_id == scope,
            message.c.control_sequence.is_not(None),
        )
        .order_by(message.c.control_sequence.desc())
        .limit(1)
    )


async def causal_component_ids(
    connection: AsyncConnection, request_ids: tuple[UUID, ...]
) -> tuple[UUID, ...]:
    """Recover request trees plus the original inputs of a rejected reply event."""
    if not request_ids:
        return ()
    rows = await connection.execute(
        sql_text("""
        WITH RECURSIVE ancestors AS (
          SELECT id, parent_request_id FROM message WHERE id = ANY(:ids)
          UNION
          SELECT parent.id, parent.parent_request_id FROM ancestors child
          JOIN message event ON event.id = child.id
          LEFT JOIN native_attempt failed ON event.source = :unpublished_reply_source
            AND failed.id = CASE WHEN event.source = :unpublished_reply_source
                                 THEN event.source_message_id::uuid END
            AND failed.conversation_id = event.source_conversation_id
            AND failed.product_outcome #>> '{followup_input,id}' = event.id::text
          CROSS JOIN LATERAL (
            SELECT child.parent_request_id AS id
            UNION
            SELECT value::uuid
            FROM jsonb_array_elements_text(
              failed.product_outcome #> '{followup_input,affected_input_ids}'
            )
          ) edge
          JOIN message parent ON parent.id = edge.id
            AND parent.source_conversation_id = event.source_conversation_id
        ), component AS (
          SELECT id FROM ancestors WHERE parent_request_id IS NULL
          UNION
          SELECT child.id FROM message child
          JOIN component parent ON child.parent_request_id = parent.id
        ) SELECT id FROM component ORDER BY id
        """),
        {
            "ids": list(request_ids),
            "unpublished_reply_source": UNPUBLISHED_REPLY_SOURCE,
        },
    )
    return tuple(rows.scalars())


async def _lock_ids(
    connection: AsyncConnection, column: Column[UUID], condition: ColumnElement[bool]
) -> None:
    locked = (
        select(column).where(condition).order_by(column).with_for_update().subquery()
    )
    await connection.scalar(select(func.count()).select_from(locked))


async def cancel_unentered_actions(
    connection: AsyncConnection,
    request_ids: tuple[UUID, ...] | Select[tuple[UUID]],
    timestamp: datetime,
) -> None:
    """Cancel only commitments whose executor has never entered."""
    eligible = (
        select(action.c.id)
        .where(
            action.c.origin_message_id.in_(request_ids),
            action.c.attempts == 0,
            action.c.status.in_(("queued", "executing")),
        )
        .order_by(action.c.id)
        .with_for_update()
        .correlate(None)
    )
    await connection.execute(
        update(action)
        .where(action.c.id.in_(eligible))
        .values(
            status="cancelled",
            completed_at=timestamp,
            decided_at=func.coalesce(action.c.decided_at, timestamp),
            result={"type": "action_cancelled_v1", "reason_code": "owner_stopped"},
        )
    )
    await connection.execute(
        update(workspace_approval)
        .where(
            workspace_approval.c.origin_id.in_(request_ids),
            workspace_approval.c.state.in_(("offered", "approved")),
        )
        .values(
            state="finished",
            request=None,
            finished_at=timestamp,
            result={"status": "failed", "code": "cancelled", "known_no_effect": True},
        )
    )


def _whole_drive_file(ref: object) -> DriveFileRef | None:
    fields = cast(dict[str, object], ref) if isinstance(ref, dict) else {}
    if fields.get("kind") == "drive_file" and fields.get("page") is None:
        try:
            return DriveFileRef.model_validate(fields)
        except ValueError:
            pass  # Opaque committed references retain exact fingerprint matching.
    return None


class MessageStore:
    def __init__(
        self,
        engine: Database,
        *,
        workspace: WorkspaceHost | None = None,
        work_available: Callable[[UUID], Awaitable[bool]] | None = None,
    ) -> None:
        self._engine = engine
        self._workspace = workspace
        self._work_available = work_available

    async def initialize_paused(self, source_conversation_id: str) -> None:
        """Prepare one empty conversation's canonical pause without delivery."""
        _nonempty(source_conversation_id, "source conversation id")
        async with self._engine.begin() as connection:
            await lock_conversation(connection, source_conversation_id)
            existing = await connection.scalar(select(message.c.id).limit(1))
            if existing is not None:
                raise PersistenceDefect("conversation state is already initialized")
            timestamp, identifier = datetime.now(UTC), uuid4()
            sequence = await connection.scalar(control_sequence.next_value())
            await connection.execute(
                postgresql_insert(message).values(
                    id=identifier,
                    role="owner",
                    text="pause",
                    source="initialize_state",
                    source_conversation_id=source_conversation_id,
                    source_message_id=str(identifier),
                    created_at=timestamp,
                    processed_at=timestamp,
                    request_state="completed",
                    control_kind="pause",
                    control_sequence=sequence,
                    control_targets=[],
                )
            )

    async def submit(
        self,
        submission_id: UUID,
        text: str,
        ref: object,
        uploads: tuple[WebUpload, ...],
        *,
        control: OwnerControl | None = None,
        scope: str,
        spool: Path,
        pages: Path = DEFAULT_EXPORT,
    ) -> InboundInsert:
        from jarvis.attachments import ingress_manifest, register_ingress

        if control is not None and (
            control not in ("pause", "resume")
            or text != control
            or ref is not None
            or uploads
        ):
            raise ValueError("invalid owner control")

        def fingerprint(reference: object) -> str | None:
            try:
                return hashlib.sha256(
                    canonical_json_bytes(
                        {
                            "text": text,
                            "ref": reference,
                            **({"control": control} if control is not None else {}),
                            "files": [
                                [item.filename, item.size, item.sha256]
                                for item in uploads
                            ],
                        }
                    )
                ).hexdigest()
            except (ValueError, RecursionError):
                return None

        whole_file = _whole_drive_file(ref)
        digest = fingerprint(whole_file.model_dump() if whole_file is not None else ref)
        live_work = False
        if isinstance(ref, dict) and cast(dict[str, object], ref).get("kind") == "todo":
            try:
                target = TodoRef.model_validate(ref)
            except ValueError as exc:
                raise InvalidReference("invalid work reference") from exc
            # A committed submission may replay even when the work item vanished.
            async with self._engine.connect() as connection:
                already_submitted = await connection.scalar(
                    select(message.c.id).where(
                        message.c.source == "web",
                        message.c.source_message_id == str(submission_id),
                    )
                )
            if already_submitted is None and self._work_available is not None:
                live_work = await self._work_available(UUID(target.id))
        async with self._engine.begin() as connection:
            await lock_conversation(connection, scope)
            existing = (
                (
                    await connection.execute(
                        select(*_STORED_COLUMNS).where(
                            message.c.source == "web",
                            message.c.source_message_id == str(submission_id),
                        )
                    )
                )
                .mappings()
                .one_or_none()
            )
            if existing is not None:
                original_home: dict[str, object] = existing["home"] or {}
                committed = original_home.get("request_sha256")
                if (
                    existing["source_conversation_id"] == scope
                    and existing["role"] == "owner"
                    and isinstance(committed, str)
                    and (
                        committed == digest
                        or (
                            whole_file is not None
                            and committed
                            == fingerprint(whole_file.model_dump(exclude_none=True))
                        )
                    )
                ):
                    return InboundInsert(_stored_message(existing), False)
                raise SubmissionConflict("submission id is already committed")
            if digest is None:
                raise InvalidReference("invalid reference")
            home: dict[str, object] = {"request_sha256": digest, "ref": None}
            if ref is not None:
                from jarvis.home_reads import reference_context

                try:
                    validated = whole_file or HOME_REF_ADAPTER.validate_python(ref)
                except ValueError as exc:
                    raise InvalidReference("invalid reference") from exc
                enrollment = None
                if isinstance(validated, DriveFileRef) and self._workspace is not None:
                    enrollment = await asyncio.to_thread(self._workspace.enrollment)
                if isinstance(validated, TodoRef):
                    context = (
                        {"ref": validated.model_dump(mode="json")}
                        if live_work
                        else None
                    )
                else:
                    context = await reference_context(
                        connection,
                        scope,
                        validated.model_dump(mode="json"),
                        pages,
                        drive_subject=None
                        if enrollment is None
                        else enrollment.subject,
                    )
                if context is None:
                    raise InvalidReference("that reference is no longer available")
                home.update(context)
            selection = None
            if control is None:
                selection = (
                    await connection.execute(
                        select(
                            owner_chat_route.c.model, owner_chat_route.c.effort
                        ).where(
                            owner_chat_route.c.conversation_id == scope,
                            owner_chat_route.c.route == "antigravity_personal",
                        )
                    )
                ).one_or_none()
            result = await append_waking_input(
                connection,
                role="owner",
                source="web",
                text=text,
                source_conversation_id=scope,
                source_message_id=str(submission_id),
                created_at=datetime.now(UTC),
                attachment_manifest=ingress_manifest(uploads),
                home=home,
                route_owner="main" if selection is None else "antigravity_personal",
            )
            if selection is not None:
                await connection.execute(
                    insert(agy_chat_turn).values(
                        app_turn_id=result.message.id,
                        conversation_id=scope,
                        request_digest=digest,
                        model=selection.model,
                        effort=selection.effort,
                    )
                )
            if uploads:
                await register_ingress(
                    connection,
                    result.message.id,
                    uploads,
                    spool=spool,
                )
            if control is not None:
                return InboundInsert(
                    await self._apply_control(connection, result.message, control), True
                )
            return result

    async def _apply_control(
        self, connection: AsyncConnection, command: StoredMessage, kind: OwnerControl
    ) -> StoredMessage:
        scope = command.source_conversation_id
        retained = (
            latest_control(scope)
            .with_only_columns(
                case((message.c.control_kind == "pause", message.c.control_targets))
            )
            .correlate(None)
            .scalar_subquery()
        )
        target_array = func.coalesce(
            retained, literal([], message.c.control_targets.type)
        )
        if kind == "pause":
            current = (
                select(message.c.id)
                .where(
                    message.c.source_conversation_id == scope,
                    waking_input_identity,
                    message.c.route_owner == "main",
                    message.c.id != command.id,
                    message.c.request_state.in_(("pending", "waiting")),
                )
                .order_by(message.c.id)
                .with_for_update()
                .subquery()
            )
            members = (
                select(func.unnest(retained).label("id"))
                .union(select(current.c.id))
                .subquery()
            )
            target_array = func.array(
                select(members.c.id).order_by(members.c.id).scalar_subquery()
            )
        sequence, has_targets = (
            await connection.execute(
                update(message)
                .where(message.c.id == command.id)
                .values(
                    control_kind=kind,
                    control_sequence=control_sequence.next_value(),
                    control_targets=target_array,
                )
                .returning(
                    message.c.control_sequence,
                    func.cardinality(message.c.control_targets) > 0,
                )
            )
        ).one()
        targets = (
            select(func.unnest(message.c.control_targets))
            .where(message.c.id == command.id)
            .correlate(None)
        )
        if has_targets:
            await _lock_ids(connection, message.c.id, message.c.id.in_(targets))
        active = (
            select(native_attempt.c.id)
            .where(native_attempt.c.conversation_id == scope, active_native_attempt)
            .with_for_update()
        )
        if kind == "resume":
            previous = latest_control(scope).where(
                message.c.control_sequence < sequence
            )
            active = active.where(previous.scalar_subquery() == "pause")
        attempt = await connection.scalar(active)
        if attempt is not None:
            await _lock_ids(
                connection,
                native_invocation.c.id,
                native_invocation.c.attempt_id == attempt,
            )
            await connection.execute(
                update(native_attempt)
                .where(native_attempt.c.id == attempt)
                .values(fenced_at=func.now())
            )
        # The acknowledgement must sort after its command, even on the same clock tick.
        timestamp = max(
            datetime.now(UTC), command.created_at + timedelta(microseconds=1)
        )
        if has_targets:
            if kind == "resume":
                await connection.execute(
                    update(message)
                    .where(
                        message.c.id.in_(targets), message.c.request_state == "stopped"
                    )
                    .values(
                        request_state="pending",
                        wait_reason=None,
                        processed_at=None,
                        trace=message.c.trace.op("-")("waiting_action_ids").op("-")(
                            "waiting_approval_refs"
                        ),
                    )
                )
            else:
                await connection.execute(
                    update(message)
                    .where(message.c.id.in_(targets))
                    .values(
                        request_state="stopped",
                        native_retry_after=None,
                        wait_reason=None,
                        processed_at=timestamp,
                        trace=message.c.trace.op("-")("waiting_action_ids")
                        .op("-")("waiting_approval_refs")
                        .op("-")("native_context_retry")
                        .op("-")("native_retry"),
                    )
                )
                await cancel_unentered_actions(connection, targets, timestamp)
        row = (
            (
                await connection.execute(
                    update(message)
                    .where(message.c.id == command.id)
                    .values(request_state="completed", processed_at=timestamp)
                    .returning(*_STORED_COLUMNS)
                )
            )
            .mappings()
            .one()
        )
        conclusion_id = uuid5(command.id, "control-conclusion")
        await connection.execute(
            postgresql_insert(message).values(
                id=conclusion_id,
                role="assistant",
                text="paused."
                if kind == "pause"
                else "resumed. entered actions retain their recorded outcome.",
                source="native_control",
                memory_admitted=memory_is_admitted(connection),
                source_conversation_id=scope,
                created_at=timestamp,
                processed_at=timestamp,
                trace={
                    "control_message_id": str(command.id),
                    "control_sequence": sequence,
                },
            )
        )

        await enqueue_notice(connection, conclusion_id)
        return _stored_message(row)

    async def next_pending_input(
        self,
        *,
        source_conversation_id: str,
        exclude_retry_routes: tuple[str | None, ...] = (),
    ) -> StoredMessage | None:
        query = (
            select(*_STORED_COLUMNS)
            .where(
                message.c.source_conversation_id == source_conversation_id,
                message.c.role.in_(("owner", "host")),
                message.c.route_owner == "main",
                message.c.request_state == "pending",
                message.c.control_kind.is_(None),
                message.c.native_retry_after.is_(None)
                | (message.c.native_retry_after <= func.now()),
                message.c.native_retry_after.is_(None) | current_native_retry(),
                message.c.processing_parked_at.is_(None),
                *(
                    native_retry_pin.is_distinct_from(route)
                    for route in exclude_retry_routes
                ),
            )
            .order_by(message.c.created_at, message.c.id)
            .limit(1)
        )
        async with self._engine.connect() as connection:
            row = (await connection.execute(query)).mappings().one_or_none()
        return _stored_message(row) if row is not None else None

    async def set_owner_chat_route(
        self,
        scope: str,
        selection: tuple[str, str] | None,
        *,
        emergency: bool = False,
    ) -> None:
        if emergency and selection is not None:
            raise ValueError("emergency disable selects main")
        async with self._engine.begin() as connection:
            await lock_conversation(connection, scope)
            unsettled = await connection.scalar(
                select(message.c.id)
                .where(
                    message.c.source_conversation_id == scope,
                    message.c.role == "owner",
                    message.c.source == "web",
                    message.c.control_kind.is_(None),
                    message.c.request_state.in_(("pending", "waiting")),
                )
                .limit(1)
            )
            if unsettled is not None and not emergency:
                raise SubmissionConflict("settle foreground work before switching")
            model, effort = selection if selection is not None else (None, None)
            values = {
                "route": "main" if selection is None else "antigravity_personal",
                "model": model,
                "effort": effort,
            }
            if emergency:
                stopped = (
                    (
                        await connection.execute(
                            update(agy_chat_turn)
                            .where(
                                agy_chat_turn.c.conversation_id == scope,
                                agy_chat_turn.c.state.in_(("queued", "prepared")),
                            )
                            .values(
                                state="settled",
                                result={
                                    "status": "cancelled",
                                    "response_id": None,
                                    "input_outcomes": [],
                                },
                            )
                            .returning(agy_chat_turn.c.app_turn_id)
                        )
                    )
                    .scalars()
                    .all()
                )
                if stopped:
                    await connection.execute(
                        update(message)
                        .where(message.c.id.in_(stopped))
                        .values(request_state="stopped", processed_at=func.now())
                    )
                await connection.execute(
                    update(native_attempt)
                    .where(
                        native_attempt.c.conversation_id == scope,
                        native_attempt.c.id.in_(
                            select(agy_chat_turn.c.attempt_id).where(
                                agy_chat_turn.c.conversation_id == scope,
                                agy_chat_turn.c.state == "possibly_sent",
                            )
                        ),
                    )
                    .values(fenced_at=func.now())
                )
            await connection.execute(
                postgresql_insert(owner_chat_route)
                .values(conversation_id=scope, **values)
                .on_conflict_do_update(index_elements=["conversation_id"], set_=values)
            )

    async def next_native_retry_at(
        self, source_conversation_id: str
    ) -> datetime | None:
        async with self._engine.connect() as connection:
            return await connection.scalar(
                select(func.min(message.c.native_retry_after)).where(
                    message.c.source_conversation_id == source_conversation_id,
                    message.c.role.in_(("owner", "host")),
                    message.c.route_owner == "main",
                    message.c.request_state == "pending",
                    message.c.control_kind.is_(None),
                    message.c.processing_parked_at.is_(None),
                    message.c.native_retry_after > func.now(),
                    current_native_retry(),
                )
            )

    async def waiting_input_count(
        self, source_conversation_id: str, *, connection: AsyncConnection
    ) -> int:
        return int(
            await connection.scalar(
                select(func.count())
                .select_from(message)
                .where(
                    message.c.source_conversation_id == source_conversation_id,
                    message.c.request_state == "waiting",
                    message.c.processing_parked_at.is_(None),
                )
            )
            or 0
        )

    async def current_control(self, source_conversation_id: str) -> str | None:
        async with self._engine.connect() as connection:
            return await connection.scalar(latest_control(source_conversation_id))

    async def paused(self, source_conversation_id: str) -> bool:
        return await self.current_control(source_conversation_id) == "pause"

    async def message_by_id(self, message_id: UUID) -> StoredMessage | None:
        async with self._engine.connect() as connection:
            row = (
                (
                    await connection.execute(
                        select(*_STORED_COLUMNS).where(message.c.id == message_id)
                    )
                )
                .mappings()
                .one_or_none()
            )
        return None if row is None else _stored_message(row)

    async def clear_parked(
        self,
        *,
        source_conversation_id: str,
        message_ids: tuple[UUID, ...],
    ) -> None:
        if not message_ids or len(set(message_ids)) != len(message_ids):
            msg = "operator release IDs must be non-empty and unique"
            raise ValueError(msg)
        async with self._engine.begin() as connection:
            await lock_conversation(connection, source_conversation_id)
            rows = (
                await connection.execute(
                    select(
                        message.c.processing_parked_at,
                        message.c.role,
                        message.c.request_state,
                        message.c.wait_reason,
                    )
                    .where(
                        message.c.source_conversation_id == source_conversation_id,
                        message.c.id.in_(message_ids),
                    )
                    .with_for_update()
                )
            ).all()
            if len(rows) != len(message_ids):
                msg = "operator release references a missing or out-of-scope message"
                raise PersistenceDefect(msg)
            if any(row.processing_parked_at is None for row in rows):
                msg = "operator release references an unparked message"
                raise PersistenceDefect(msg)
            if any(
                not releasable(row.role, row.request_state, row.wait_reason)
                for row in rows
            ):
                raise PersistenceDefect(
                    "operator repair requires live configuration-parked input"
                )
            release_cut = (
                select(func.coalesce(func.max(native_attempt.c.attempt_seq), 0))
                .where(native_attempt.c.conversation_id == source_conversation_id)
                .scalar_subquery()
            )
            await connection.execute(
                update(message)
                .where(message.c.id.in_(message_ids))
                .values(
                    processing_parked_at=None,
                    native_retry_after=None,
                    request_state="pending",
                    wait_reason=None,
                    processed_at=None,
                    trace=message.c.trace.op("-")("waiting_action_ids")
                    .op("-")("native_context_retry")
                    .op("-")("native_retry")
                    .op("||")(
                        func.jsonb_build_object(
                            "released_through_native_attempt", release_cut
                        )
                    ),
                )
            )


def _stored_message(row: RowMapping) -> StoredMessage:
    return StoredMessage(**{column.name: row[column] for column in _STORED_COLUMNS})


def _aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        msg = f"{name} must be timezone-aware"
        raise ValueError(msg)


def _nonempty(value: str, name: str) -> str:
    if not value:
        msg = f"{name} must not be empty"
        raise ValueError(msg)
    return value
