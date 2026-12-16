"""Durable llm-tools Read positions, separate from recoverable Write actions."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID

from llm_agent_kernel import (
    DispatchCompleted,
    HostRef,
    NativeDispatchLineage,
)
from llm_tools import (
    BudgetState,
    FrozenToolPlan,
    InvocationPosition,
    ParsedJson,
    PositionState,
    RecoveryRequired,
    ReplayPolicy,
    Reservation,
    Settlement,
    ToolBinding,
    ToolId,
    ToolResult,
    WebSearchInput,
    WebSearchSourceOperation,
    canonical_json_bytes,
    raw_input_digest,
    validate_tool_input,
)
from llm_tools.schema import JsonObject
from sqlalchemy import RowMapping, select, update
from sqlalchemy.dialects.postgresql import insert

from jarvis.admission import lock_tool_attempt
from jarvis.attachment_tools import SUBMISSION_READ_IDS
from jarvis.db import (
    message,
    native_attempt,
    native_invocation,
    read_position,
    workspace_approval,
)
from jarvis.event_tools import EVENT_READ_IDS
from jarvis.library_contract import LIBRARY_CONTEXT_IDS, LIBRARY_READ_IDS
from jarvis.memory_contract import MEMORY_READ_IDS, MemoryError
from jarvis.messages import causal_component_ids
from jarvis.ownership import Database, DeploymentOwnershipDefect, lock_conversation
from jarvis.receipt_tools import RECEIPT_READ_ID, original_read_position, receipt_scope
from jarvis.tool_results import completed_tool_result, host_rejected
from jarvis.work_tools import WORK_READ_IDS
from jarvis.workspace_host import (
    WORKSPACE_READ_IDS,
    NativeWorkspaceRead,
    native_read_at,
)
from jarvis.workspace_mcp import WorkspaceError

if TYPE_CHECKING:
    from jarvis.memory_service import MemoryService


# New callbacks observe current state; exact native callbacks still replay.
FRESH_READ_IDS = (
    WORK_READ_IDS
    | EVENT_READ_IDS
    | SUBMISSION_READ_IDS
    | LIBRARY_READ_IDS
    | LIBRARY_CONTEXT_IDS
    | WORKSPACE_READ_IDS
    | {
        ToolId("agent.info"),
        ToolId("agent.work_inspect"),
        ToolId("agent.input_history"),
        ToolId("agent.conversations"),
        ToolId("agent.workspace_reference"),
        ToolId("agent.observe"),
        ToolId("agent.trust_inspect"),
        ToolId("agent.trust_observe"),
    }
    | {RECEIPT_READ_ID, ToolId("web.read"), *MEMORY_READ_IDS}
)


class ReadPositionClosed(DeploymentOwnershipDefect):
    """The original native attempt ended before this position entered."""


class PostgresReadRecorder:
    def __init__(
        self,
        database: Database,
        *,
        web_source_operation: Callable[[WebSearchInput], JsonObject | None]
        | None = None,
    ) -> None:
        self._database = database
        self._reserved: dict[InvocationPosition, tuple[Reservation, bool]] = {}
        self._web_source_operation = web_source_operation
        self._web_operations: dict[InvocationPosition, JsonObject | None] = {}

    @property
    def durable(self) -> bool:
        return True

    async def recover_committed_note_save(
        self,
        *,
        position: InvocationPosition,
        arguments: dict[str, Any],
        contract: dict[str, str],
        memory: MemoryService,
        deadline: float,
        retry: bool = False,
    ) -> ToolResult | None:
        """Only a live retry may return a confirmed missing submission to prepared."""
        if (
            not str(position).startswith("native-invocation:")
            or contract["tool_id"] != "memory.save_note"
            or contract["replay_policy"] != ReplayPolicy.ReDispatchable.value
        ):
            raise ValueError("note recovery requires its original local position")
        statement = select(read_position).where(
            read_position.c.position == str(position)
        )
        async with self._database.connect() as connection:
            row = (await connection.execute(statement)).mappings().one_or_none()
        if row is None:
            return None
        if row["contract"] != contract:
            raise ValueError("note invocation contract changed")
        if row["state"] == "completed":
            return cast(ToolResult, row["result"])
        if row["state"] != "dispatched":
            return None

        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise MemoryError("unavailable")
        saved = await memory.lookup_main_note(str(position), remaining=remaining)
        if saved is None and not retry:
            return None

        async with self._database.begin() as connection:
            row = (
                (await connection.execute(statement.with_for_update())).mappings().one()
            )
            if row["contract"] != contract:
                raise ValueError("note invocation contract changed during lookup")
            if row["state"] != "dispatched":
                return cast(ToolResult | None, row["result"])
            if saved is None:
                await connection.execute(
                    update(read_position)
                    .where(read_position.c.position == str(position))
                    .values(state="prepared", updated_at=datetime.now(UTC))
                )
                return None
            receipt, digest = saved
            if digest != hashlib.sha256(arguments["text"].encode()).hexdigest():
                raise MemoryError("submission_conflict")
            reservation = Reservation(**row["reservation"])
            result: ToolResult = {
                "type": "Success",
                "value": receipt.model_dump(mode="json"),
            }
            settlement = Settlement(0, len(canonical_json_bytes(result)))
            if (
                reservation.max_attempts != 0
                or settlement.actual_output_bytes > reservation.max_output_bytes
            ):
                raise ValueError("local note receipt exceeds its original reservation")
            await connection.execute(
                update(read_position)
                .where(read_position.c.position == str(position))
                .values(
                    state="completed",
                    result=result,
                    settlement=asdict(settlement),
                    updated_at=datetime.now(UTC),
                )
            )
            return result

    async def recover_note_save(
        self,
        *,
        lineage: NativeDispatchLineage,
        binding: ToolBinding[Any, Any, Any],
        plan: FrozenToolPlan,
        arguments: dict[str, Any],
        memory: MemoryService,
        deadline: float,
    ) -> DispatchCompleted | None:
        """Recover only the exact local note write after its transaction resolves."""
        position = lineage.position
        contract = {
            "tool_id": str(binding.spec.id),
            "tool_contract_revision": binding.spec.tool_contract_revision,
            "policy_revision": binding.policy_revision,
            "plan_revision": plan.plan_revision,
            "input_digest": raw_input_digest(ParsedJson(arguments)),
            "replay_policy": binding.replay_policy.value,
        }
        result = await self.recover_committed_note_save(
            position=position,
            arguments=arguments,
            contract=contract,
            memory=memory,
            deadline=deadline,
            retry=True,
        )
        if result is not None:
            return completed_tool_result(result, HostRef(str(position)))
        return None

    async def recover_native_read(
        self,
        *,
        lineage: NativeDispatchLineage,
        binding: ToolBinding[Any, Any, Any],
        plan: FrozenToolPlan,
        arguments: dict[str, Any],
    ) -> DispatchCompleted | None:
        """Retain matching paid-read barriers across every live causal component."""
        contract = {
            "plan_revision": plan.plan_revision,
            "tool_contract_revision": binding.spec.tool_contract_revision,
            "implementation_revision": binding.implementation_revision,
            "policy_revision": binding.policy_revision,
            "effect": binding.spec.effect.value,
        }
        async with self._database.begin() as connection:
            await lock_conversation(connection, lineage.permit.scope_id)
            current = (
                (
                    await connection.execute(
                        select(native_invocation).where(
                            native_invocation.c.id == UUID(lineage.invocation_id)
                        )
                    )
                )
                .mappings()
                .one()
            )
            if (
                current["frozen_contract"] != contract
                or current["attempt_id"] != UUID(lineage.attempt_id)
                or current["tool_id"] != str(binding.spec.id)
                or tuple(current["proposal"]["input_ids"])
                != tuple(map(str, lineage.input_ids))
            ):
                raise ValueError(
                    "read dispatch contract changed after callback acceptance"
                )
            current_input = validate_tool_input(
                binding, current["proposal"]["arguments"]
            )
            argument_bytes = canonical_json_bytes(arguments)
            current_arguments = current_input.model_dump(mode="json")
            if canonical_json_bytes(current_arguments) != argument_bytes:
                raise ValueError("read arguments changed after callback acceptance")
            is_search = binding.spec.id == ToolId("web.search")
            operation: JsonObject | None = None
            if is_search:
                if self._web_source_operation is None:
                    raise ValueError("web search requires its bound source operation")
                try:
                    operation = self._web_source_operation(
                        cast(WebSearchInput, current_input)
                    )
                except ValueError:
                    return completed_tool_result(
                        {"type": "Failure", "error": {"type": "InvalidCursor"}}
                    )
                self._web_operations[lineage.position] = operation
                original = (
                    (
                        await connection.execute(
                            select(read_position)
                            .where(read_position.c.position == str(lineage.position))
                            .with_for_update()
                        )
                    )
                    .mappings()
                    .one_or_none()
                )
                if original is not None:
                    expected = {
                        "tool_id": str(binding.spec.id),
                        "tool_contract_revision": binding.spec.tool_contract_revision,
                        "policy_revision": binding.policy_revision,
                        "plan_revision": plan.plan_revision,
                        "input_digest": raw_input_digest(ParsedJson(arguments)),
                        "replay_policy": binding.replay_policy.value,
                        "web_source_operation": operation,
                    }
                    if original["contract"] != expected:
                        raise ValueError("original web search contract changed")
                    if original["state"] == "completed":
                        return completed_tool_result(original["result"])
                    if operation is None and original["state"] in {
                        "dispatched",
                        "uncertain",
                    }:
                        # This exact stored contract proves no network was possible.
                        await connection.execute(
                            update(read_position)
                            .where(read_position.c.position == str(lineage.position))
                            .values(state="prepared", updated_at=datetime.now(UTC))
                        )
            workspace_read = binding.spec.id in WORKSPACE_READ_IDS
            if workspace_read:
                access = native_read_at(lineage.position)
                if access is None:
                    raise ValueError("workspace read is outside its native callback")
                original = await connection.scalar(
                    select(read_position.c.contract).where(
                        read_position.c.position == str(lineage.position)
                    )
                )
                if original is not None and original.get("workspace_grant_id") != str(
                    access.grant_id
                ):
                    return host_rejected("workspace_grant_changed")
            if binding.replay_policy is ReplayPolicy.ReDispatchable:
                # Exact read callbacks can repeat. Note writes have separate recovery.
                await connection.execute(
                    update(read_position)
                    .where(
                        read_position.c.position == str(lineage.position),
                        read_position.c.state == "dispatched",
                        read_position.c.contract["replay_policy"].as_string()
                        == binding.replay_policy.value,
                    )
                    .values(state="prepared", updated_at=datetime.now(UTC))
                )
            if binding.spec.id in FRESH_READ_IDS and not workspace_read:
                return None
            unfinished = set(
                (
                    await connection.execute(
                        select(message.c.id).where(
                            message.c.source_conversation_id == lineage.permit.scope_id,
                            message.c.id.in_(tuple(map(UUID, lineage.input_ids))),
                            message.c.role.in_(("owner", "host")),
                            message.c.control_kind.is_(None),
                            message.c.processing_parked_at.is_(None),
                            message.c.request_state.in_(("pending", "waiting")),
                        )
                    )
                ).scalars()
            )
            if not unfinished:
                return None
            component = await causal_component_ids(connection, tuple(unfinished))
            if workspace_read:
                access = native_read_at(lineage.position)
                assert access is not None
                approval = workspace_approval.c
                recovered_approval = (
                    select(approval.id)
                    .where(
                        approval.id.in_(access.approval_ids),
                        approval.scope == lineage.permit.scope_id,
                        approval.invocation_id == native_invocation.c.id,
                        approval.state == "finished",
                        approval.result["status"].as_string() == "complete",
                        native_invocation.c.tool_id == str(binding.spec.id),
                        native_invocation.c.proposal["arguments"]
                        == current["proposal"]["arguments"],
                    )
                    .exists()
                )
                outstanding = await connection.scalar(
                    select(read_position.c.position)
                    .select_from(native_invocation)
                    .join(
                        native_attempt,
                        native_attempt.c.id == native_invocation.c.attempt_id,
                    )
                    .join(read_position, original_read_position())
                    .where(
                        *receipt_scope(lineage.permit.scope_id, component),
                        native_invocation.c.id != UUID(lineage.invocation_id),
                        native_invocation.c.validation == "accepted",
                        read_position.c.state.in_(("dispatched", "uncertain")),
                        read_position.c.contract["workspace_source_digest"].as_string()
                        == access.source_digest,
                        ~recovered_approval,
                    )
                    .limit(1)
                )
                if outstanding is not None:
                    return _paid_read_barrier(outstanding, "paid_read_outcome_unknown")
                return None
            # The deployment owner serializes read-position writers on this connection.
            # Fetch the immutable result after selecting its original position.
            rows = await connection.execute(
                select(
                    native_invocation.c.attempt_id,
                    native_invocation.c.frozen_contract,
                    native_invocation.c.proposal["arguments"].label("arguments"),
                    read_position.c.position,
                    read_position.c.state,
                    read_position.c.contract,
                )
                .select_from(native_invocation)
                .join(
                    native_attempt,
                    native_attempt.c.id == native_invocation.c.attempt_id,
                )
                .outerjoin(read_position, original_read_position())
                .where(
                    *receipt_scope(lineage.permit.scope_id, component),
                    native_invocation.c.id != UUID(lineage.invocation_id),
                    native_invocation.c.tool_id == str(binding.spec.id),
                    native_invocation.c.validation == "accepted",
                )
                .order_by(native_attempt.c.attempt_seq, native_invocation.c.ordinal)
            )
            completed_position: str | None = None
            for row in rows.mappings():
                same_contract = row["frozen_contract"] == contract
                if not is_search:
                    prior_arguments = row["arguments"]
                    if same_contract:
                        prior_input = validate_tool_input(binding, prior_arguments)
                        prior_arguments = prior_input.model_dump(mode="json")
                    if canonical_json_bytes(prior_arguments) != argument_bytes:
                        continue
                position = row["position"]
                if position is None or row["state"] == "prepared":
                    continue
                if is_search:
                    if row["state"] == "completed":
                        continue
                    if "web_source_operation" not in row["contract"]:
                        return _paid_read_barrier(
                            position, "paid_read_contract_changed"
                        )
                    previous = row["contract"]["web_source_operation"]
                    if previous is not None:
                        previous = WebSearchSourceOperation.model_validate(
                            previous
                        ).model_dump(mode="json")
                        if previous == operation:
                            return _paid_read_barrier(
                                position, "paid_read_outcome_unknown"
                            )
                    continue
                if row["state"] in {"dispatched", "uncertain"} and (
                    row["contract"].get("replay_policy")
                    == ReplayPolicy.BilledOnce.value
                    or binding.replay_policy is ReplayPolicy.BilledOnce
                ):
                    return _paid_read_barrier(
                        position,
                        "paid_read_outcome_unknown"
                        if same_contract
                        else "paid_read_contract_changed",
                    )
                if (
                    row["state"] == "completed"
                    and same_contract
                    and row["attempt_id"] != UUID(lineage.attempt_id)
                ):
                    completed_position = position
            if completed_position is None:
                return None
            result = (
                await connection.execute(
                    select(read_position.c.result).where(
                        read_position.c.position == completed_position
                    )
                )
            ).scalar_one()
            return completed_tool_result(result, HostRef(completed_position))

    async def recover_budget(
        self, *, lineage: NativeDispatchLineage, budgets: BudgetState
    ) -> None:
        """Restore charges for this callback's original position."""
        position = lineage.position
        async with self._database.connect() as connection:
            row = (
                await connection.execute(
                    select(
                        read_position.c.state,
                        read_position.c.reservation,
                        read_position.c.settlement,
                    ).where(read_position.c.position == str(position))
                )
            ).one_or_none()
        if row is None:
            return
        if row.state in {"dispatched", "uncertain"}:
            raise RecoveryRequired("original paid read outcome is uncertain")
        if row.reservation is None:
            return
        if not await budgets.reserve(position, Reservation(**row.reservation)):
            raise ValueError("original read charges exceed the frozen budget")
        if row.settlement is not None:
            await budgets.settle(position, Settlement(**row.settlement))

    async def occupy(
        self,
        *,
        position: InvocationPosition,
        tool_id: ToolId,
        tool_contract_revision: str,
        policy_revision: str,
        plan_revision: str,
        input_digest: str,
        replay_policy: ReplayPolicy,
    ) -> PositionState:
        contract: dict[str, Any] = {
            "tool_id": str(tool_id),
            "tool_contract_revision": tool_contract_revision,
            "policy_revision": policy_revision,
            "plan_revision": plan_revision,
            "input_digest": input_digest,
            "replay_policy": replay_policy.value,
        }
        if tool_id in WORKSPACE_READ_IDS:
            access = native_read_at(position)
            if access is None:
                raise ValueError("workspace read position lacks its native grant")
            contract["workspace_grant_id"] = str(access.grant_id)
            contract["workspace_source_digest"] = access.source_digest
        if tool_id == ToolId("web.search"):
            if position not in self._web_operations:
                raise ValueError(
                    "web source operation was not staged for this invocation"
                )
            contract["web_source_operation"] = self._web_operations[position]
        async with self._database.begin() as connection:
            await connection.execute(
                insert(read_position)
                .values(position=str(position), contract=contract, state="prepared")
                .on_conflict_do_nothing(index_elements=["position"])
            )
            row = (
                (
                    await connection.execute(
                        select(read_position)
                        .where(read_position.c.position == str(position))
                        .with_for_update()
                    )
                )
                .mappings()
                .one()
            )
            if row["contract"] != contract:
                raise ValueError("read position was occupied by a different invocation")
            return _state(row)

    async def reserve(
        self,
        *,
        position: InvocationPosition,
        budgets: BudgetState,
        reservation: Reservation,
    ) -> bool:
        async with self._database.begin() as connection:
            row = (
                (
                    await connection.execute(
                        select(read_position)
                        .where(read_position.c.position == str(position))
                        .with_for_update()
                    )
                )
                .mappings()
                .one()
            )
            if row["reservation"] is not None and row["reservation"] != asdict(
                reservation
            ):
                raise ValueError("read position reservation changed")
            existing = self._reserved.get(position)
            if existing is not None:
                if existing[0] != reservation:
                    raise ValueError("read position reservation changed")
                if not existing[1]:
                    return False
                return await budgets.reserve(position, reservation)
            accepted = await budgets.reserve(position, reservation)
            await connection.execute(
                update(read_position)
                .where(read_position.c.position == str(position))
                .values(
                    reservation=asdict(reservation) if accepted else None,
                    updated_at=datetime.now(UTC),
                )
            )
            self._reserved[position] = (reservation, accepted)
            return accepted

    async def dispatch_started(
        self, *, position: InvocationPosition, replay_policy: ReplayPolicy
    ) -> PositionState:
        invocation_id = UUID(position.removeprefix("native-invocation:"))
        if position != f"native-invocation:{invocation_id}":
            raise ValueError("a durable read requires its native invocation position")
        async with self._database.begin() as connection:
            attempt = (
                (
                    await connection.execute(
                        select(native_attempt.c.id, native_attempt.c.conversation_id)
                        .join(
                            native_invocation,
                            native_invocation.c.attempt_id == native_attempt.c.id,
                        )
                        .where(native_invocation.c.id == invocation_id)
                    )
                )
                .mappings()
                .one()
            )
            await lock_conversation(connection, attempt["conversation_id"])
            _, admission_open = await lock_tool_attempt(connection, attempt["id"])
            if not admission_open:
                raise ReadPositionClosed("native read authority is no longer live")
            row = (
                (
                    await connection.execute(
                        select(read_position)
                        .where(read_position.c.position == str(position))
                        .with_for_update()
                    )
                )
                .mappings()
                .one()
            )
            if row["contract"]["replay_policy"] != replay_policy.value:
                raise ValueError("read replay policy changed")
            if row["state"] != "prepared":
                return _state(row)
            reservation = self._reserved.get(position)
            if reservation is None or not reservation[1]:
                raise ValueError("read dispatch has no accepted current reservation")
            await connection.execute(
                update(read_position)
                .where(read_position.c.position == str(position))
                .values(state="dispatched", updated_at=datetime.now(UTC))
            )
            return PositionState(None, False)

    async def dispatch_abandoned(
        self,
        *,
        position: InvocationPosition,
        replay_policy: ReplayPolicy,
        actual_attempts: int,
        lease_recovered: bool,
    ) -> None:
        del position, replay_policy, actual_attempts, lease_recovered
        raise ValueError("durable reads do not automatically reconcile unknown charges")

    async def uncertain(self, *, position: InvocationPosition) -> None:
        async with self._database.begin() as connection:
            changed = await connection.scalar(
                update(read_position)
                .where(
                    read_position.c.position == str(position),
                    read_position.c.state.in_(("dispatched", "uncertain")),
                )
                .values(state="uncertain", updated_at=datetime.now(UTC))
                .returning(read_position.c.position)
            )
            if changed is None:
                raise ValueError("read uncertainty has no dispatched position")

    async def terminalize_and_settle(
        self,
        *,
        position: InvocationPosition,
        budgets: BudgetState,
        result: ToolResult,
        settlement: Settlement,
    ) -> ToolResult:
        canonical_json_bytes(result)
        reserved = self._reserved.get(position)
        if reserved is None or not reserved[1]:
            if settlement.actual_attempts != 0:
                raise ValueError("unreserved read cannot spend external attempts")
        elif (
            settlement.actual_attempts > reserved[0].max_attempts
            or settlement.actual_output_bytes > reserved[0].max_output_bytes
        ):
            raise ValueError("read settlement exceeds its reservation")
        async with self._database.begin() as connection:
            if result["type"] == "Success" and isinstance(
                access := native_read_at(position), NativeWorkspaceRead
            ):
                try:
                    await access.require_current(connection)
                except WorkspaceError as exc:
                    result = host_rejected(exc.kind).result
                    settlement = Settlement(
                        settlement.actual_attempts, len(canonical_json_bytes(result))
                    )
            row = (
                (
                    await connection.execute(
                        select(read_position)
                        .where(read_position.c.position == str(position))
                        .with_for_update()
                    )
                )
                .mappings()
                .one()
            )
            if row["state"] == "uncertain":
                raise ValueError("uncertain read cannot accept a fabricated terminal")
            if row["result"] is not None and (
                row["result"] != result or row["settlement"] != asdict(settlement)
            ):
                raise ValueError("read position terminal result changed")
            if reserved is not None and reserved[1]:
                await budgets.settle(position, settlement)
            await connection.execute(
                update(read_position)
                .where(read_position.c.position == str(position))
                .values(
                    state="completed",
                    result=result,
                    settlement=asdict(settlement),
                    updated_at=datetime.now(UTC),
                )
            )
        return result


def _state(row: RowMapping) -> PositionState:
    return PositionState(
        cast(ToolResult | None, row["result"]),
        row["state"] in {"dispatched", "uncertain"},
    )


def _paid_read_barrier(position: str, code: str) -> DispatchCompleted:
    return completed_tool_result(
        {"type": "Failure", "error": {"type": "HostRejected", "code": code}},
        HostRef(position),
    )
