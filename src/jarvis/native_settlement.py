"""Settle a native attempt against the current authority of its original inputs."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID, uuid4

from llm_agent_kernel import CancellationToken, NativeDefect
from provider_runtime.agent_runtime import (
    AgentFailure,
    AgentQuotaExhausted,
    codex_wire_request_fit,
)
from sqlalchemy import (
    ColumnElement,
    RowMapping,
    case,
    func,
    insert,
    literal,
    select,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.codex_config import NATIVE_ROUTES
from jarvis.db import (
    message,
    native_attempt,
    native_input_delivery,
    native_invocation,
    proven_native_delivery,
)
from jarvis.messages import (
    UNPUBLISHED_REPLY_SOURCE,
    append_waking_input,
    latest_control,
    native_fault_retry_used,
    native_retry_evidence,
    queue_native_retry,
)
from jarvis.native_journal import (
    SealedNativeTurn,
    lock_native_attempt,
    neon_capacity_evidence,
)
from jarvis.native_protocol import (
    NATIVE_REQUEST_SCHEMA,
    JarvisTerminal,
    RenderedTerminal,
)
from jarvis.native_publication import publish_product
from jarvis.ownership import Database, lock_conversation, memory_is_admitted

if TYPE_CHECKING:
    from provider_runtime.agent_runtime.neon_control import NeonFirstSampleRefusal

    from jarvis.admission import JarvisOwner
    from jarvis.workspace_host import WorkspaceHost

LOGGER = logging.getLogger(__name__)
_ACTIVE_REQUEST = native_attempt.c.request["schema_version"].as_string() == (
    NATIVE_REQUEST_SCHEMA
)
_ACTIVE_ROUTE = case((_ACTIVE_REQUEST, native_attempt.c.request["route"].as_string()))


@dataclass(frozen=True, slots=True)
class ProductSettlement:
    """The disposition written by this transaction, if any."""

    status: Literal["committed", "failed", "stale"] | None = None
    eligibility_changed: bool = False


class StaleNativeProduct(NativeDefect):
    """The original delivery no longer has product settlement authority."""


async def commit_product(
    database: Database,
    owner: JarvisOwner,
    turn: SealedNativeTurn,
    final: JarvisTerminal,
    rendered: RenderedTerminal,
    *,
    recovering: bool = False,
    workspace: WorkspaceHost | None = None,
) -> ProductSettlement:
    await owner.require_current(owner.permit("jarvis-product:" + turn.attempt_id))
    async with database.begin() as connection:
        attempt, inputs = await _product_inputs(connection, owner, turn.attempt_id)
        if attempt["terminal_at"] is None:
            raise NativeDefect("product settlement lacks a native terminal")
        if attempt["settled"]:
            return ProductSettlement()
        delivered_count = await connection.scalar(
            select(func.count())
            .select_from(native_input_delivery)
            .where(
                native_input_delivery.c.attempt_id == attempt["id"],
                proven_native_delivery,
            )
        )
        if not inputs or len(inputs) != delivered_count:
            raise StaleNativeProduct(
                "original input lifecycle invalidates this terminal"
            )
        if not recovering and (
            attempt["fenced_at"] is not None
            or attempt["owner_epoch"] != str(owner.token)
        ):
            # Fencing ends live authority. Recovery can still settle this seal.
            return ProductSettlement()
        settled_outcomes, response_id = await publish_product(
            connection,
            owner,
            turn.attempt_id,
            inputs,
            final,
            rendered,
            workspace=workspace,
        )
        await connection.execute(
            update(native_attempt)
            .where(native_attempt.c.id == attempt["id"])
            .values(
                recovery_pending=False,
                product_outcome={
                    "status": "committed",
                    "response_id": response_id,
                    "input_outcomes": settled_outcomes,
                },
            )
        )
    return ProductSettlement("committed")


async def _product_inputs(
    connection: AsyncConnection,
    owner: JarvisOwner,
    attempt_id: str,
    *,
    delivery: ColumnElement[bool] = proven_native_delivery,
) -> tuple[RowMapping, dict[UUID, RowMapping]]:
    await lock_conversation(connection, owner.scope_id)
    delivered = tuple(
        (
            await connection.execute(
                select(native_input_delivery.c.message_id).where(
                    native_input_delivery.c.attempt_id == UUID(attempt_id),
                    delivery,
                )
            )
        ).scalars()
    )
    rows = (
        (
            await connection.execute(
                select(
                    message.c.id,
                    message.c.source_conversation_id,
                    message.c.role,
                    message.c.source,
                    message.c.request_state,
                    message.c.processing_parked_at,
                    message.c.native_retry_after,
                    message.c.trace,
                )
                .where(message.c.id.in_(delivered))
                .order_by(message.c.id)
                .with_for_update()
            )
        )
        .mappings()
        .all()
    )
    attempt = (
        (
            await connection.execute(
                select(
                    native_attempt.c.id,
                    native_attempt.c.conversation_id,
                    native_attempt.c.attempt_seq,
                    native_attempt.c.terminal_at,
                    native_attempt.c.fenced_at,
                    native_attempt.c.recovery_pending,
                    native_attempt.c.owner_epoch,
                    native_attempt.c.product_outcome.is_not(None).label("settled"),
                    native_attempt.c.request["control_sequence"]
                    .as_integer()
                    .label("control_sequence"),
                )
                .where(native_attempt.c.id == UUID(attempt_id))
                .with_for_update()
            )
        )
        .mappings()
        .one_or_none()
    )
    if attempt is None:
        raise NativeDefect("product settlement lacks its original attempt")
    if attempt["conversation_id"] != owner.scope_id:
        raise NativeDefect("product settlement is outside this conversation")
    inputs: dict[UUID, RowMapping] = {}
    prior: dict[UUID, UUID] = {}
    for row in rows:
        if (
            row["source_conversation_id"] != owner.scope_id
            or row["role"] not in {"owner", "host"}
            or row["processing_parked_at"] is not None
            or row["request_state"] not in {"pending", "waiting"}
            or (
                attempt["attempt_seq"]
                <= row["trace"].get("released_through_native_attempt", 0)
            )
        ):
            continue
        inputs[row["id"]] = row
        previous = row["trace"].get("native_attempt_id")
        if previous is not None and previous != attempt_id:
            prior[row["id"]] = UUID(previous)
    if not inputs:
        return attempt, inputs

    # Controls target messages. Even a prepared later delivery may have reached
    # the wire. The conversation lock keeps both sets stable during settlement.
    candidates = literal(list(inputs), message.c.control_targets.type).any_()
    control = message.alias("control")
    controlled = (
        select(message.c.id)
        .join(control, control.c.control_targets.any(message.c.id))
        .where(
            message.c.id == candidates,
            control.c.source_conversation_id == owner.scope_id,
            control.c.control_sequence > attempt["control_sequence"],
        )
    )
    redelivered = (
        select(native_input_delivery.c.message_id)
        .join(native_attempt, native_attempt.c.id == native_input_delivery.c.attempt_id)
        .where(
            native_input_delivery.c.message_id == candidates,
            native_input_delivery.c.state != "rejected",
            native_attempt.c.conversation_id == owner.scope_id,
            native_attempt.c.attempt_seq > attempt["attempt_seq"],
        )
    )
    revoked = set(await connection.scalars(controlled.union(redelivered)))
    if prior:
        prior_ids = literal(
            list(set(prior.values())), message.c.control_targets.type
        ).any_()
        newer = set(
            await connection.scalars(
                select(native_attempt.c.id).where(
                    native_attempt.c.id == prior_ids,
                    native_attempt.c.attempt_seq > attempt["attempt_seq"],
                )
            )
        )
        revoked.update(
            identifier for identifier, previous in prior.items() if previous in newer
        )
    return attempt, {key: row for key, row in inputs.items() if key not in revoked}


async def _fail_inputs(
    connection: AsyncConnection,
    owner: JarvisOwner,
    inputs: dict[UUID, RowMapping],
    reason: str,
    *,
    attempt_id: str | None,
    route: str | None = None,
    continuation: Literal["capacity", "full"] | None = None,
    reply_unpublished: bool = False,
) -> None:
    """Reserve one new execution, or wait for capacity without taking it."""
    parked: dict[UUID, RowMapping] = {}
    retry_at = (
        (await connection.execute(select(func.now()))).scalar_one()
        + timedelta(seconds=30)
        if continuation is not None
        else None
    )
    for identifier, row in inputs.items():
        previous = native_retry_evidence(row["trace"])
        fault_used = continuation is not None and native_fault_retry_used(row)
        if (
            continuation is None
            or attempt_id is None
            or route not in NATIVE_ROUTES
            or retry_at is None
            or (continuation != "capacity" and fault_used)
        ):
            parked[identifier] = row
            continue
        await queue_native_retry(
            connection,
            row,
            attempt_id=attempt_id,
            route=route,
            selection=("pinned" if previous.get("selection") == "pinned" else "fresh"),
            reason=reason,
            fault_retry_used=fault_used or continuation != "capacity",
            retry_at=retry_at,
        )
    if not parked:
        return
    timestamp = datetime.now(UTC)
    for identifier, row in parked.items():
        if reason == "context_window_exceeded":
            failure = "the model reached its context limit while retrying"
        else:
            failure = reason
        trace = {**row["trace"], "failure_code": failure}
        if reply_unpublished:
            trace["reply_unpublished"] = True
        else:
            trace.pop("reply_unpublished", None)
        if attempt_id is not None:
            trace["native_attempt_id"] = attempt_id
        trace.pop("waiting_action_ids", None)
        trace.pop("waiting_approval_refs", None)
        await connection.execute(
            update(message)
            .where(message.c.id == identifier)
            .values(
                request_state="waiting",
                wait_reason="configuration",
                processed_at=None,
                processing_parked_at=timestamp,
                trace=trace,
            )
        )
    await connection.execute(
        insert(message).values(
            id=uuid4(),
            role="host",
            source="native_failure",
            source_conversation_id=owner.scope_id,
            text="native processing paused",
            processed_at=timestamp,
            memory_admitted=memory_is_admitted(connection),
            trace={"native_attempt_id": attempt_id} if attempt_id is not None else {},
        )
    )


async def defer_first_sample_refusal(
    owner: JarvisOwner, attempt_id: str, refusal: NeonFirstSampleRefusal
) -> ProductSettlement | None:
    """Atomically retain a fenced adapter refusal and its pending input disposition."""
    await owner.require_current(owner.permit("jarvis-product:" + attempt_id))
    identifier = UUID(attempt_id)
    async with owner.database.begin() as connection:
        row = await lock_native_attempt(
            connection,
            owner,
            attempt_id,
            _ACTIVE_ROUTE.label("route"),
            native_attempt.c.local_outcome,
            native_attempt.c.native_binding,
            native_attempt.c.request["native_root"].as_string().label("root"),
            native_attempt.c.submission_evidence["type"]
            .as_string()
            .label("submission"),
            native_attempt.c.terminal["status"].as_string().label("terminal_status"),
            live=False,
        )
        local: dict[str, Any] = row["local_outcome"] or {}
        binding: dict[str, Any] = row["native_binding"] or {}
        if (
            row["route"] != "google_neon"
            or row["owner_epoch"] != str(owner.token)
            or row["settled"]
            or row["fenced_at"] is None
            or row["submission"] != "AgentAccepted"
            or row["terminal_status"] == "succeeded"
            or binding.get("native_turn_id") != refusal.turn_id
            or binding.get("session_ref", {}).get("native_session_id") != row["root"]
            or local.get("neon_may_have_delivered") is not None
            or local.get("neon_refusal") is not None
            or local.get("neon_children")
            or local.get("fence_reason") in {"owner_stop", "cancelled"}
            or await connection.scalar(
                select(native_invocation.c.id)
                .where(native_invocation.c.attempt_id == identifier)
                .limit(1)
            )
            or await connection.scalar(
                select(native_input_delivery.c.attempt_id)
                .where(
                    native_input_delivery.c.attempt_id == identifier,
                    native_input_delivery.c.mode == "steer",
                    native_input_delivery.c.state != "rejected",
                )
                .limit(1)
            )
        ):
            return None
        _, inputs = await _product_inputs(
            connection,
            owner,
            attempt_id,
            delivery=(
                native_input_delivery.c.was_waking
                & (native_input_delivery.c.mode == "initial")
                & (native_input_delivery.c.state != "rejected")
            ),
        )
        observed = datetime.now(UTC)
        reason = "neon_" + refusal.reason
        for item in inputs.values():
            previous = native_retry_evidence(item["trace"])
            await queue_native_retry(
                connection,
                item,
                attempt_id=attempt_id,
                route=row["route"],
                selection="pinned"
                if previous.get("selection") == "pinned"
                else "fresh",
                reason=reason,
                fault_retry_used=native_fault_retry_used(item),
                retry_at=observed,
            )
        outcome: dict[str, Any] = {
            "local_outcome": {
                **local,
                "neon_refusal": asdict(refusal),
                "neon_capacity": neon_capacity_evidence(
                    refusal.reason, refusal.retry_after, observed
                ),
            },
            "recovery_pending": False,
        }
        if row["terminal_at"] is not None:
            outcome["product_outcome"] = {
                "status": "failed" if inputs else "stale",
                "reason": reason,
            }
        await connection.execute(
            update(native_attempt)
            .where(native_attempt.c.id == identifier)
            .values(**outcome)
        )
        # A capacity wait is not foreground progress. Let the normal wake recheck.
        return ProductSettlement("failed" if row["terminal_at"] is not None else None)


async def park_unadmitted_input(
    owner: JarvisOwner, identifier: UUID, cancellation: CancellationToken, reason: str
) -> bool:
    await owner.require_current(owner.permit("jarvis-hold:" + str(identifier)))
    async with owner.database.begin() as connection:
        await lock_conversation(connection, owner.scope_id)
        if await connection.scalar(latest_control(owner.scope_id)) == "pause":
            return False
        row = (
            (
                await connection.execute(
                    select(message.c.id, message.c.trace)
                    .where(
                        message.c.id == identifier,
                        message.c.source_conversation_id == owner.scope_id,
                        message.c.request_state == "pending",
                        message.c.processing_parked_at.is_(None),
                        message.c.native_retry_after.is_(None)
                        | (message.c.native_retry_after <= func.now()),
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None or cancellation.cancelled:
            return False
        await _fail_inputs(
            connection, owner, {identifier: row}, reason, attempt_id=None
        )
        return True


# Inspect the status only when the kernel actually solicited an interruption.
_fence_reason = native_attempt.c.local_outcome["fence_reason"].as_string()
native_loss_product = case(
    (
        _fence_reason.in_(("cancelled", "owner_stop")),
        native_attempt.c.terminal["status"].as_string() == "cancelled",
    ),
    else_=_fence_reason.in_(("native_protocol_fault", "NativeSubmissionConflict")),
)
never_submitted = _ACTIVE_REQUEST & (
    native_attempt.c.submission_evidence["type"].as_string() == "AgentNotSubmitted"
)


async def consume_fenced_losses(
    owner: JarvisOwner,
    *,
    attempt_id: UUID | None = None,
    confirmed_unsubmitted_quota: frozenset[UUID] | None = None,
) -> ProductSettlement:
    """Consume prepared waking deliveries once, under their original authority."""
    status: Literal["failed", "stale"] | None = None
    changed = False
    work = native_attempt.c.recovery_pending & native_attempt.c.terminal_at.is_(None)
    if confirmed_unsubmitted_quota is None:
        work &= ~func.coalesce(never_submitted, False)
    if attempt_id is not None:
        work = (native_attempt.c.id == attempt_id) & (
            work
            | (
                native_attempt.c.terminal_at.is_not(None)
                & native_attempt.c.product_outcome.is_(None)
                & native_loss_product
            )
        )
    while True:
        async with owner.database.begin() as connection:
            await lock_conversation(connection, owner.scope_id)
            pending = (
                (
                    await connection.execute(
                        select(
                            native_attempt.c.id,
                            native_attempt.c.submission_evidence,
                            native_attempt.c.terminal_at,
                            native_attempt.c.recovery_pending,
                            _ACTIVE_ROUTE.label("route"),
                            native_attempt.c.local_outcome["control_receipts"].label(
                                "controls"
                            ),
                            _fence_reason.label("fence_reason"),
                        )
                        .where(
                            native_attempt.c.conversation_id == owner.scope_id,
                            native_attempt.c.fenced_at.is_not(None),
                            work,
                        )
                        .order_by(native_attempt.c.attempt_seq)
                        .limit(1)
                    )
                )
                .mappings()
                .one_or_none()
            )
            if pending is None:
                return ProductSettlement(status, eligibility_changed=changed)
            identifier = str(pending["id"])
            affected = False
            if pending["recovery_pending"]:
                controls: dict[str, dict[str, str]] = pending["controls"] or {}
                unsent = tuple(
                    receipt["input_id"]
                    for receipt in controls.values()
                    if receipt["operation"] == "steer"
                    and receipt["disposition"] in {"rejected", "not_sent"}
                )
                _, inputs = await _product_inputs(
                    connection,
                    owner,
                    identifier,
                    delivery=(
                        native_input_delivery.c.was_waking
                        & (native_input_delivery.c.state != "rejected")
                        & native_input_delivery.c.delivery_id.not_in(unsent)
                    ),
                )
                affected = bool(inputs)
                evidence: dict[str, object] = pending["submission_evidence"] or {}
                continuation: Literal["capacity", "full"] | None = None
                if pending["fence_reason"] == "NativeSubmissionConflict":
                    reason = "the model protocol needs repair"
                elif pending["fence_reason"] == "native_protocol_fault":
                    reason = "the model protocol needs repair"
                elif evidence.get("type") == "AgentSubmissionRejected":
                    submitted = (
                        await connection.execute(
                            select(native_attempt.c.request["submitted_request"]).where(
                                native_attempt.c.id == pending["id"]
                            )
                        )
                    ).scalar_one()
                    measured = codex_wire_request_fit(submitted)
                    LOGGER.error(
                        "native start size mismatch: attempt=%s "
                        "fitted=%s/%s stock=%s/%s characters",
                        identifier,
                        measured.actual_chars,
                        measured.max_chars,
                        evidence["actual_chars"],
                        evidence["max_chars"],
                    )
                    reason = (
                        f"jarvis measured {measured.actual_chars} of "
                        f"{measured.max_chars} characters. the model host refused "
                        f"{evidence['actual_chars']} of {evidence['max_chars']} "
                        "characters"
                    )
                elif evidence.get("type") == "AgentNotSubmitted":
                    if (
                        confirmed_unsubmitted_quota is not None
                        and pending["id"] in confirmed_unsubmitted_quota
                    ):
                        reason = "codex_quota_before_activity"
                        continuation = "capacity"
                    elif pending["route"] == "agy_neon":
                        reason = "native_effects_uncertain"
                    else:
                        reason = "the model request was not submitted"
                        continuation = "full"
                else:
                    # Host receipts reconcile registered writes. They cannot prove
                    # non-entry for the turn's unjournaled native effects.
                    reason = "native_effects_uncertain"
                await _fail_inputs(
                    connection,
                    owner,
                    inputs,
                    reason,
                    attempt_id=identifier,
                    route=pending["route"],
                    continuation=continuation,
                )
                changed |= affected
            changes: dict[str, Any] = {"recovery_pending": False}
            if pending["terminal_at"] is not None:
                status = "failed" if affected else "stale"
                changes["product_outcome"] = {
                    "status": status,
                    "reason": pending["fence_reason"],
                }
            await connection.execute(
                update(native_attempt)
                .where(native_attempt.c.id == pending["id"])
                .values(**changes)
            )


async def fail_native_product(
    owner: JarvisOwner,
    turn: SealedNativeTurn,
    content_error: str | None = None,
) -> ProductSettlement:
    """Settle the original failure under the affected inputs' current authority."""
    attempt_id = turn.attempt_id
    failure = content_error or turn.terminal.failure
    await owner.require_current(owner.permit("jarvis-product:" + attempt_id))
    timestamp = datetime.now(UTC)
    reason = (
        "context_window_exceeded"
        if isinstance(failure, AgentFailure)
        and failure.cause == "context_window_exceeded"
        else "codex_limit_uncertain_effects"
        if isinstance(failure, AgentQuotaExhausted)
        else failure
        if isinstance(failure, str)
        else "the native provider did not complete this turn"
    )
    delivery = proven_native_delivery
    if content_error is None:
        # An accepted seal proves the opening, never a later steer.
        delivery |= (native_input_delivery.c.mode == "initial") & (
            native_input_delivery.c.state == "prepared"
        )
    delivery &= native_input_delivery.c.was_waking
    async with owner.database.begin() as connection:
        attempt, inputs = await _product_inputs(
            connection, owner, attempt_id, delivery=delivery
        )
        if attempt["settled"]:
            return ProductSettlement()
        if attempt["terminal_at"] is None:
            raise NativeDefect("provider failure settlement requires its original seal")
        status = "failed" if inputs else "stale"
        product: dict[str, object] = {"status": status, "reason": reason}
        if attempt["recovery_pending"]:
            await _fail_inputs(
                connection,
                owner,
                inputs,
                reason,
                attempt_id=attempt_id,
                reply_unpublished=content_error is not None,
            )
            followup_inputs = tuple(
                identifier
                for identifier, row in inputs.items()
                if row["source"] != UNPUBLISHED_REPLY_SOURCE
            )
            if content_error is not None and followup_inputs:
                parent = (
                    await connection.execute(
                        select(native_input_delivery.c.message_id)
                        .where(
                            native_input_delivery.c.attempt_id == attempt["id"],
                            native_input_delivery.c.message_id.in_(followup_inputs),
                        )
                        .order_by(native_input_delivery.c.ordinal)
                        .limit(1)
                    )
                ).scalar_one()
                event = await append_waking_input(
                    connection,
                    role="host",
                    source=UNPUBLISHED_REPLY_SOURCE,
                    text="the final response could not be published",
                    source_conversation_id=owner.scope_id,
                    source_message_id=attempt_id,
                    created_at=timestamp,
                    parent_request_id=parent,
                )
                product["followup_input"] = {
                    "id": str(event.message.id),
                    "affected_input_ids": sorted(map(str, followup_inputs)),
                }
        await connection.execute(
            update(native_attempt)
            .where(native_attempt.c.id == attempt["id"])
            .values(
                fenced_at=attempt["fenced_at"] or timestamp,
                recovery_pending=False,
                product_outcome=product,
            )
        )
        return ProductSettlement(
            status, eligibility_changed=bool(inputs) and attempt["recovery_pending"]
        )
