"""Bind native waits to approval receipts and hand them off to result events."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, String, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.db import message, native_attempt, native_invocation, workspace_approval

_CARD = workspace_approval.c


def _offers(scope: str, origin_id: UUID) -> Select[tuple[UUID]]:
    # For reads the connector chooses and records the exact proven waking input.
    return (
        select(_CARD.id)
        .select_from(workspace_approval)
        .join(native_invocation, native_invocation.c.id == _CARD.invocation_id)
        .join(native_attempt, native_attempt.c.id == native_invocation.c.attempt_id)
        .where(
            _CARD.id == _CARD.approval_ref,
            _CARD.scope == scope,
            _CARD.origin_id == origin_id,
            native_attempt.c.conversation_id == scope,
            native_invocation.c.validation == "accepted",
            native_invocation.c.request_message_id.is_(None)
            | (native_invocation.c.request_message_id == origin_id),
        )
    )


async def has_deferred_workspace_approval(
    conn: AsyncConnection, scope: str, origin_id: UUID, attempt_id: UUID
) -> bool:
    return (
        await conn.scalar(
            _offers(scope, origin_id).where(native_attempt.c.id == attempt_id).limit(1)
        )
        is not None
    )


async def resolve_workspace_approval_wait(
    conn: AsyncConnection, scope: str, origin_id: UUID, refs: set[UUID]
) -> tuple[list[str], UUID | None] | None:
    """Return unresolved refs and any handoff, or None for an invalid binding."""
    offers = await conn.scalars(_offers(scope, origin_id).where(_CARD.id.in_(refs)))
    if not refs or refs != set(offers):
        return None
    results = (
        await conn.execute(
            select(_CARD.approval_ref, message.c.id)
            .select_from(workspace_approval)
            .join(message, message.c.source_message_id == _CARD.id.cast(String))
            .where(
                _CARD.scope == scope,
                _CARD.origin_id == origin_id,
                _CARD.approval_ref.in_(refs),
                _CARD.state == "finished",
                _CARD.result["status"].as_string() != "replaced",
                message.c.role == "host",
                message.c.source == "workspace_approval",
                message.c.source_conversation_id == scope,
                message.c.parent_request_id == origin_id,
            )
            .order_by(message.c.created_at, message.c.id)
        )
    ).all()
    unresolved = sorted(map(str, refs - {row.approval_ref for row in results}))
    return unresolved, None if unresolved else results[-1].id


async def release_workspace_approval_wait(
    conn: AsyncConnection,
    scope: str,
    origin_id: UUID,
    approval_ref: UUID,
    result_message_id: UUID,
    timestamp: datetime,
) -> None:
    """Apply the appended terminal result in the connector's locked transaction."""
    ref = str(approval_ref)
    waiting = (
        (message.c.id == origin_id)
        & (message.c.source_conversation_id == scope)
        & (message.c.request_state == "waiting")
        & (message.c.wait_reason == "workspace_approval")
        & message.c.trace["waiting_approval_refs"].contains([ref])
    )
    trace = await conn.scalar(select(message.c.trace).where(waiting))
    if trace is None:
        return
    remaining = [item for item in trace.pop("waiting_approval_refs") if item != ref]
    if remaining:
        trace["waiting_approval_refs"] = remaining
    else:
        trace["continued_by"] = str(result_message_id)
    await conn.execute(
        update(message)
        .where(waiting)
        .values(
            request_state="waiting" if remaining else "completed",
            wait_reason="workspace_approval" if remaining else None,
            processed_at=None if remaining else timestamp,
            trace=trace,
        )
    )
