"""Stopped inventory and current admission; historical bytes remain evidence."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Text,
    and_,
    case,
    cast,
    func,
    literal,
    or_,
    select,
    text,
)

from jarvis._atomic_json import private_output
from jarvis.actions import unfinished_action_or_worker_ack
from jarvis.agent_tools import (
    AGENT_IMPLEMENTATION_REVISION,
    AGENT_WRITE_IDS,
    agent_implementation,
)
from jarvis.antigravity_personal import turn_owns_attempt
from jarvis.db import (
    APPLICATION_SCHEMA_REVISION,
    action,
    agy_chat_turn,
    message,
    native_attempt,
    native_invocation,
    nexus_library_command,
    read_position,
)
from jarvis.messages import (
    causal_component_ids,
    current_native_retry,
    latest_control,
    waking_input_identity,
)
from jarvis.native_protocol import (
    NATIVE_OUTPUT_NAME,
    NATIVE_REQUEST_SCHEMA,
    JarvisNativeMessage,
)
from jarvis.ownership import Database, lock_conversation
from jarvis.parked import held_repair_attempts
from jarvis.write_tools import (
    GMAIL_CREATE_DRAFT_SPEC,
    RETIRED_DRAFT_WRITE_IDS,
    WORKSPACE_MAIL_IMPLEMENTATION,
)


@dataclass(frozen=True, slots=True)
class OwnerControl:
    id: UUID
    kind: str
    sequence: int
    targets: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class MaintenanceWork:
    control: OwnerControl | None
    resumable: tuple[UUID, ...]
    pending: bool
    unsettled: tuple[UUID, ...]
    home_commands: tuple[tuple[UUID, str, UUID], ...]


def _resumable(
    scope: str, paused_targets: ColumnElement[object]
) -> ColumnElement[bool]:
    return (
        (message.c.source_conversation_id == scope)
        & waking_input_identity
        & (
            message.c.request_state.in_(("pending", "waiting"))
            | (
                (message.c.request_state == "stopped")
                & message.c.id.in_(select(func.unnest(paused_targets)))
            )
        )
    )


async def maintenance_work(database: Database, *, scope: str) -> MaintenanceWork:
    async with database.connect() as connection:
        row = (
            await connection.execute(
                latest_control(scope).add_columns(
                    message.c.id, message.c.control_sequence, message.c.control_targets
                )
            )
        ).one_or_none()
        control = (
            None
            if row is None
            else OwnerControl(
                row.id,
                row.control_kind,
                row.control_sequence,
                tuple(row.control_targets),
            )
        )
        paused_targets = (
            control.targets if control is not None and control.kind == "pause" else ()
        )
        ids = literal(list(paused_targets), message.c.control_targets.type)
        requests = (
            await connection.execute(
                select(
                    message.c.id,
                    (
                        (message.c.request_state == "pending")
                        & message.c.processing_parked_at.is_(None)
                    ).label("pending"),
                )
                .where(_resumable(scope, ids))
                .order_by(message.c.id)
            )
        ).all()
        attempt = native_attempt.c
        unsettled = await connection.scalars(
            select(attempt.id)
            .where(
                attempt.conversation_id == scope,
                attempt.product_outcome.is_(None),
                attempt.terminal_at.is_not(None) | attempt.recovery_pending,
            )
            .order_by(attempt.attempt_seq)
        )
        commands = (
            await connection.execute(
                select(
                    nexus_library_command.c.id,
                    nexus_library_command.c.scope,
                    nexus_library_command.c.account_id,
                ).where(
                    nexus_library_command.c.origin["kind"].as_string() == "home",
                    nexus_library_command.c.receipt.is_(None),
                )
            )
        ).tuples()
        return MaintenanceWork(
            control,
            tuple(row.id for row in requests),
            any(row.pending for row in requests),
            tuple(unsettled),
            tuple(commands),
        )


class NativeActivationDefect(RuntimeError):
    def __init__(self, detail: str, identifier: UUID | str | None = None) -> None:
        super().__init__(detail)
        self.identifier = identifier


def _retired_mail(
    tool: ColumnElement[str], contract: ColumnElement[object]
) -> ColumnElement[bool]:
    return tool.in_(RETIRED_DRAFT_WRITE_IDS) | (
        (tool == GMAIL_CREATE_DRAFT_SPEC.id)
        & contract["implementation_revision"]
        .as_string()
        .is_distinct_from(WORKSPACE_MAIL_IMPLEMENTATION)
    )


async def require_native_data(database: Database, *, conversation_id: str) -> None:
    async with database.connect() as connection:
        revision = await connection.scalar(
            text("SELECT version_num FROM alembic_version")
        )
        if revision != APPLICATION_SCHEMA_REVISION:
            raise NativeActivationDefect("target requires its own application schema")
        attempt = native_attempt.c
        call = native_invocation.c
        position = read_position.c
        turn = agy_chat_turn.c
        subscriber_attempt = None
        for claim, owned in await connection.execute(
            select(turn.attempt_id, turn_owns_attempt()).where(
                turn.conversation_id == conversation_id,
                turn.state.in_(("queued", "prepared", "possibly_sent")),
                turn.attempt_id.is_not(None),
            )
        ):
            if not owned:
                raise NativeActivationDefect(
                    "subscriber turn does not own its native attempt", claim
                )
            subscriber_attempt = claim
        scoped = attempt.conversation_id == conversation_id
        recoverable = attempt.product_outcome.is_(None) & (
            attempt.terminal_at.is_not(None)
            | attempt.recovery_pending
            | attempt.fenced_at.is_(None)
        )
        paid = position.state.in_(("dispatched", "uncertain")) & (
            position.contract["replay_policy"].as_string() == "BilledOnce"
        )
        paused_targets = (
            latest_control(conversation_id)
            .with_only_columns(
                case((message.c.control_kind == "pause", message.c.control_targets))
            )
            .correlate(None)
            .scalar_subquery()
        )
        resumable = _resumable(conversation_id, paused_targets)
        retries = (
            select(message.c.id)
            .where(resumable, message.c.native_retry_after.is_not(None))
            .cte("resumable_retry")
            .prefix_with("MATERIALIZED")
        )
        agent_revisions = {tool: agent_implementation(tool) for tool in AGENT_WRITE_IDS}
        checks = (
            (
                "retired native attempt requires original-release disposition",
                select(attempt.id).where(
                    scoped,
                    attempt.id.is_distinct_from(subscriber_attempt),
                    or_(
                        attempt.request["schema_version"]
                        .as_string()
                        .is_distinct_from(NATIVE_REQUEST_SCHEMA),
                        attempt.request["output"]["name"]
                        .as_string()
                        .is_distinct_from(NATIVE_OUTPUT_NAME),
                        attempt.request["output"]["schema"].is_distinct_from(
                            JarvisNativeMessage.model_json_schema()
                        ),
                    ),
                    recoverable | attempt.id.in_(held_repair_attempts(conversation_id)),
                ),
            ),
            (
                "retired native retry requires original-release disposition",
                select(message.c.id)
                .join(retries, retries.c.id == message.c.id)
                .where(current_native_retry().is_not(True)),
            ),
            (
                "retired action requires a disposition under the original release",
                select(action.c.id)
                .join(message, message.c.id == action.c.origin_message_id)
                .where(
                    message.c.source_conversation_id == conversation_id,
                    or_(
                        action.c.execution_contract["schema_version"]
                        .as_string()
                        .is_distinct_from("jarvis.action.v2"),
                        and_(
                            action.c.tool_name.like("agent.%"),
                            action.c.execution_contract["implementation_revision"]
                            .as_string()
                            .is_distinct_from(
                                case(
                                    agent_revisions,
                                    value=action.c.tool_name,
                                    else_=AGENT_IMPLEMENTATION_REVISION,
                                )
                            ),
                        ),
                        action.c.tool_name.like("codex.%"),
                        _retired_mail(action.c.tool_name, action.c.execution_contract),
                    ),
                    unfinished_action_or_worker_ack(),
                ),
            ),
            (
                "retired mail invocation requires original-release disposition",
                select(call.id)
                .join(native_attempt, attempt.id == call.attempt_id)
                .where(
                    scoped,
                    recoverable,
                    call.validation == "accepted",
                    call.reply_receipt.is_(None),
                    _retired_mail(call.tool_id, call.frozen_contract),
                ),
            ),
            (
                "retired paid read requires a disposition under the original release",
                select(position.position).where(
                    ~position.position.startswith("native-invocation:"), paid
                ),
            ),
        )
        for detail, query in checks:
            identifier = await connection.scalar(query.limit(1))
            if identifier is not None:
                raise NativeActivationDefect(detail, identifier)
        invocation_position = func.coalesce(
            func.nullif(call.read_position, ""),
            "native-invocation:" + cast(call.id, Text),
        )
        candidates = (
            await connection.execute(
                select(position.position, call.proposal)
                .select_from(read_position)
                .join(native_invocation, position.position == invocation_position)
                .join(native_attempt, attempt.id == call.attempt_id)
                .where(
                    paid,
                    select(message.c.id).where(resumable).exists(),
                    ~position.contract.has_key("web_source_operation"),
                    scoped,
                    call.tool_id == "web.search",
                    call.validation == "accepted",
                )
            )
        ).all()
        if candidates:
            resumable_ids = await connection.scalars(
                select(message.c.id).where(resumable)
            )
            component = set(
                await causal_component_ids(connection, tuple(resumable_ids))
            )
            if component:
                for address, proposal in candidates:
                    if component.intersection(map(UUID, proposal["input_ids"])):
                        raise NativeActivationDefect(
                            "retired web search requires original-release disposition",
                            address,
                        )
        inference = await connection.scalar(
            text("""
                SELECT decision_id FROM model_decision
                WHERE terminal IS NULL AND submission IS NULL
                LIMIT 1
            """)
        )
        if inference is not None:
            raise NativeActivationDefect(
                "retired inference requires a disposition under the original release",
                inference,
            )


async def cutover_native(
    database: Database,
    *,
    directory: Path,
    conversation_id: str,
) -> int:
    """Retain private obligations before a stopped, explicitly managed cutover."""
    envelope = {
        "schema_version": "jarvis-one-main-inventory.v2",
        "recorded_at": datetime.now(UTC).isoformat(),
        "conversation_id": conversation_id,
    }
    queries = {
        "actions": """SELECT to_jsonb(a)::text FROM action a JOIN message m
          ON m.id=a.origin_message_id WHERE m.source_conversation_id=:scope
          AND a.status IN ('queued','awaiting_approval','executing','uncertain')
          ORDER BY a.created_at,a.id""",
        "reminders": """SELECT to_jsonb(a)::text FROM action a JOIN message m
          ON m.id=a.origin_message_id WHERE m.source_conversation_id=:scope
          AND a.tool_name='schedule.wake' ORDER BY a.created_at,a.id""",
        "requests": """SELECT to_jsonb(m)::text FROM message m
          WHERE m.source_conversation_id=:scope AND m.role IN ('owner','host')
          AND (m.request_state IN ('pending','waiting','stopped')
            OR m.processing_parked_at IS NOT NULL) ORDER BY m.created_at,m.id""",
        "pending_library_gestures": """SELECT to_jsonb(c)::text
          FROM nexus_library_command c
          WHERE c.scope=:scope AND c.origin->>'kind'='home' AND c.receipt IS NULL
          ORDER BY c.created_at,c.id""",
        "pending_notices": """SELECT to_jsonb(n)::text FROM home_notice n
          WHERE n.provider_id IS NULL ORDER BY n.created_at,n.id""",
        "unsettled_attempts": """SELECT to_jsonb(a)::text FROM native_attempt a
          WHERE a.conversation_id=:scope AND a.product_outcome IS NULL
          ORDER BY a.attempt_seq""",
    }
    count = 0
    with private_output(directory / "one-main-cutover.json") as stream:
        async with database.begin() as connection:
            await connection.execute(
                text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            )
            await lock_conversation(connection, conversation_id)
            control = await connection.scalar(latest_control(conversation_id))
            if control not in {"pause", "resume"}:
                raise RuntimeError(
                    "cutover inventory requires initialized owner control"
                )
            envelope["owner_control"] = control

            stream.write(b"{")
            for index, name in enumerate(sorted(envelope.keys() | queries.keys())):
                if index:
                    stream.write(b",")
                stream.write(json.dumps(name).encode() + b":")
                if name in envelope:
                    stream.write(
                        json.dumps(envelope[name], ensure_ascii=False).encode()
                    )
                    continue

                stream.write(b"[")
                separator = b""
                # psycopg keeps a named server cursor and fetches one row at a time.
                async with connection.stream_scalars(
                    text(queries[name]),
                    {"scope": conversation_id},
                    execution_options={"yield_per": 1},
                ) as rows:
                    async for row in rows:
                        stream.write(separator)
                        stream.write(row.encode())
                        separator = b","
                        count += 1
                stream.write(b"]")
            stream.write(b"}\n")
    return count


def require_native_files(directory: Path) -> None:
    if any(
        (directory / name).exists()
        for name in (
            "paused.json",
            "admission.json",
            "session-ref.json",
            "memory-rebuild-admission.json",
        )
    ):
        raise RuntimeError(
            "retired local authority requires stopped original-release disposition"
        )


__all__ = ["cutover_native", "require_native_data", "require_native_files"]
