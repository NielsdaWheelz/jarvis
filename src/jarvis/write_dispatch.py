"""Persist, execute, and reconcile admitted application writes."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol, cast
from uuid import UUID, uuid4

from llm_agent_kernel import (
    CancellationToken,
    DispatchResult,
    DispatchSuspended,
    HostRef,
    NativeDispatchLineage,
    OwnerToken,
    ToolDispatchDefect,
    ToolDispatchLineage,
    WaitingFor,
)
from llm_tools import (
    BudgetState,
    EffectId,
    ExecutionContext,
    FrozenToolPlan,
    ParsedJson,
    Principal,
    RecoveryRequired,
    ReplayPolicy,
    Scope,
    ToolBinding,
    ToolEffect,
    ToolExecutor,
    ToolId,
    ToolResult,
    raw_input_digest,
)
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncConnection
from universal_memory.tools import MEMORY_SAVE_NOTE_SPEC

from jarvis._secrets import contains_secret
from jarvis.action_contracts import ACTION_MAX_ATTEMPTS, ExecutionContract
from jarvis.action_requests import ActionRequest
from jarvis.actions import (
    LOCAL_RETRY_ACTION_IDS,
    ActionPositionRecorder,
    ActionStore,
    StoredAction,
    action_replay_result,
    followup_placement,
    retired_worker_action,
    validate_workspace_receipt,
    workspace_invocation_live,
)
from jarvis.admission import AdmissionClosed, ExactToolBudgetFactory
from jarvis.agent_control import AgentController
from jarvis.agent_tools import (
    AGENT_WRITE_IDS,
    AgentDelegateInput,
    AgentError,
    AgentFeedbackInput,
    AgentPlacement,
    AgentSendInput,
    AgentStartInput,
    AgentStopAssignmentInput,
    AgentTargetInput,
    AgentTrustGrantInput,
    AgentWorktreeRemoveInput,
    AgentWriteTarget,
)
from jarvis.attachments import AttachmentStore
from jarvis.library_contract import LIBRARY_MUTATION_IDS
from jarvis.mail_files import MailFileFailure, MailFiles
from jarvis.nexus_library import LibraryPending, LibraryStore
from jarvis.presence import Presence
from jarvis.read_dispatch import ReadToolDispatcher
from jarvis.read_positions import ReadPositionClosed
from jarvis.tool_results import NoTelemetry, completed_tool_result, host_rejected
from jarvis.work import WorkRecoveryRequired, WorkStore
from jarvis.work_tools import WORK_MUTATION_IDS
from jarvis.workspace_catalog import NativeCall
from jarvis.workspace_enrollment import WorkspaceEnrollment
from jarvis.workspace_mcp import (
    WorkspaceError,
    workspace_attempts,
)
from jarvis.workspace_write_models import (
    DriveWriteReceipt,
    FrozenCompose,
)
from jarvis.workspace_writes import WorkspaceWrites
from jarvis.write_connectors import (
    WorkspaceWriteEntry,
    submission_source_id,
    workspace_failure,
    write_rpc_limit,
)
from jarvis.write_tools import WRITE_TOOL_IDS

_INVALID_INPUT: ToolResult = {"type": "Failure", "error": {"type": "InvalidInput"}}
LOGGER = logging.getLogger(__name__)


class WriteAuthority(Protocol):
    async def require_live_request(
        self, lineage: NativeDispatchLineage, request_ref: UUID
    ) -> bool: ...


class WriteToolDispatcher:
    """Serialize admitted callbacks and retain entered effects until settlement."""

    def __init__(
        self,
        *,
        checkpoint: WriteAuthority,
        owner_token: OwnerToken,
        actions: ActionStore,
        workspace_writes: WorkspaceWrites,
        workspace_grant: Callable[[], WorkspaceEnrollment | None],
        attachments: AttachmentStore,
        mail_files: MailFiles,
        agents: AgentController,
        read: ReadToolDispatcher,
        presence: Presence,
        source_conversation_id: str,
        host_secrets: tuple[str, ...],
        dispatch_lane: asyncio.Lock,
    ) -> None:
        self._checkpoint = checkpoint
        self._owner_token = owner_token
        self._actions = actions
        self._workspace_writes = workspace_writes
        self._workspace_grant = workspace_grant
        self._attachments = attachments
        self._mail_files = mail_files
        self._agents = agents
        self._read = read
        self._presence = presence
        self._source_conversation_id = source_conversation_id
        self._host_secrets = host_secrets
        self._dispatch_lane = dispatch_lane
        self._effects: set[asyncio.Task[DispatchResult]] = set()
        self._closing = False
        self.on_effect_settled: Callable[[], None] = lambda: None

    async def dispatch(
        self,
        *,
        binding: ToolBinding[Any, Any, Any],
        validated_input: object,
        plan: FrozenToolPlan,
        budgets: BudgetState,
        cancellation: CancellationToken,
        lineage: ToolDispatchLineage,
    ) -> DispatchResult:
        if plan.catalog_view.binding(binding.spec.id) is not binding:
            raise ToolDispatchDefect("binding differs from its frozen plan")
        if not isinstance(lineage, NativeDispatchLineage):
            raise ToolDispatchDefect(
                "durable tool dispatch requires a native invocation"
            )
        if binding.spec.effect is ToolEffect.Read:
            async with self._dispatch_lane:
                return await self._read.dispatch(
                    binding=binding,
                    validated_input=validated_input,
                    plan=plan,
                    budgets=budgets,
                    cancellation=cancellation,
                    lineage=lineage,
                )
        if binding.spec.effect is not ToolEffect.Write:
            raise ToolDispatchDefect("durable dispatch requires a read or write")
        detached = False

        async def invoke() -> DispatchResult:
            async with self._dispatch_lane:
                if cancellation.cancelled or self._closing:
                    return host_rejected("write_admission_stopped")
                if binding.spec.id == MEMORY_SAVE_NOTE_SPEC.id:
                    try:
                        return await self._read.save_note(
                            binding=binding,
                            validated_input=validated_input,
                            plan=plan,
                            budgets=budgets,
                            cancellation=cancellation,
                            lineage=lineage,
                        )
                    except ReadPositionClosed:
                        return host_rejected("write_admission_stopped")
                if not isinstance(validated_input, ActionRequest):
                    raise ToolDispatchDefect("application write needs ActionRequest")
                try:
                    result = await self._dispatch_action(
                        binding=binding,
                        request=cast(ActionRequest[BaseModel], validated_input),
                        plan=plan,
                        budgets=budgets,
                        cancellation=cancellation,
                        lineage=lineage,
                    )
                except AdmissionClosed:
                    return host_rejected("write_admission_stopped")
                if detached and result.host_ref is not None:
                    await self._publish_outcome(UUID(result.host_ref))
                return result

        task = asyncio.create_task(
            invoke(), name=f"jarvis-write:{lineage.invocation_id}"
        )
        self._effects.add(task)
        task.add_done_callback(lambda _task: self.on_effect_settled())
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            detached = True
            raise

    async def _dispatch_action(
        self,
        *,
        binding: ToolBinding[Any, Any, Any],
        request: ActionRequest[BaseModel],
        plan: FrozenToolPlan,
        budgets: BudgetState,
        cancellation: CancellationToken,
        lineage: NativeDispatchLineage,
    ) -> DispatchResult:
        request_id = UUID(request.request_ref)
        owner_request = await self._checkpoint.require_live_request(lineage, request_id)
        await self._read.recover_budget(lineage=lineage, budgets=budgets)
        tool_id = binding.spec.id
        payload = request.arguments
        if (
            isinstance(payload, AgentFeedbackInput)
            and request.existing_action_ref is None
            and not owner_request
        ):
            return host_rejected("feedback_requires_owner_request")
        if (
            isinstance(payload, AgentWorktreeRemoveInput)
            and request.existing_action_ref is None
            and not owner_request
        ):
            return host_rejected("worktree_removal_requires_owner_request")
        arguments = request.model_dump(mode="json")
        if request.existing_action_ref is None:
            linked = await self._actions.action_for_invocation(
                UUID(lineage.invocation_id)
            )
            if linked is not None:
                require_current_action_binding(linked, plan)
                if (
                    linked.tool_name != tool_id
                    or linked.origin_message_id != request_id
                    or linked.arguments != arguments
                ):
                    raise ToolDispatchDefect("linked action changed its request")
                if (
                    tool_id in AGENT_WRITE_IDS
                    and linked.status == "queued"
                    and linked.attempts == 0
                ):
                    if cancellation.cancelled or self._closing:
                        return host_rejected("write_admission_stopped")
                    result = await execute_recorded_action(
                        self._actions,
                        action_id=linked.id,
                        binding=binding,
                        plan=plan,
                        budgets=budgets,
                        source_conversation_id=self._source_conversation_id,
                        presence=self._presence,
                    )
                    self._agents.delegations.notify_changed()
                    return result
                return _existing_action_result(linked)

        def before_entry_failure(exc: WorkspaceError) -> DispatchResult:
            # Preparation and admission have not entered this mutation.
            exc.known_no_effect = True
            service, operation = (
                (payload.product, payload.name)
                if isinstance(payload, NativeCall)
                else str(tool_id).split(".", 1)
            )
            failure = workspace_failure(exc, service=service, operation=operation)
            return completed_tool_result(
                {"type": "Failure", "error": failure.model_dump(mode="json")}
            )

        grant = self._workspace_grant() if tool_id in WRITE_TOOL_IDS else None
        authorize: Callable[[AsyncConnection | None], Awaitable[None]] | None = None
        if tool_id in WRITE_TOOL_IDS:
            if grant is None:
                return before_entry_failure(WorkspaceError("grant_unavailable"))

            async def authorize_workspace(connection: AsyncConnection | None) -> None:
                if cancellation.cancelled or self._closing:
                    raise WorkspaceError("cancelled")
                if connection is None:
                    async with self._actions.engine.connect() as local:
                        await authorize_workspace(local)
                    return
                if (
                    lineage.permit.scope_id != self._source_conversation_id
                    or lineage.permit.owner_token != self._owner_token
                    or not await workspace_invocation_live(
                        connection, lineage, request_id, tool_id
                    )
                ):
                    raise WorkspaceError("invocation_unavailable")
                current = self._workspace_grant()
                if current is None or (
                    current.grant_id,
                    current.account,
                    current.subject,
                ) != (grant.grant_id, grant.account, grant.subject):
                    raise WorkspaceError("grant_unavailable")

            authorize = authorize_workspace
            try:
                await authorize_workspace(None)
            except WorkspaceError as exc:
                return before_entry_failure(exc)
        if request.existing_action_ref is not None:
            selected = await self._actions.action_in_component(
                request_id, UUID(request.existing_action_ref)
            )
            if selected is None:
                return host_rejected("action_reference_outside_request")
            try:
                require_current_action_binding(selected, plan)
            except RuntimeError:
                return host_rejected("action_reference_contract_changed")
            if (
                selected.tool_name != binding.spec.id
                or selected.payload != payload.model_dump(mode="json")
            ):
                return host_rejected("action_reference_contract_changed")
            return _existing_action_result(selected)
        if binding.replay_policy not in {
            ReplayPolicy.BilledOnce,
            ReplayPolicy.ReDispatchable,
        }:
            raise ToolDispatchDefect("write replay policy has no action contract")
        if contains_secret(arguments, self._host_secrets):
            return completed_tool_result(dict(_INVALID_INPUT))
        capture: AgentWriteTarget | AgentPlacement | AgentError | None = None
        placement: AgentPlacement | None = None
        if isinstance(payload, AgentDelegateInput) and payload.target is not None:
            capture = await self._agents.locate(
                ToolId("agent.send"),
                AgentSendInput(
                    target=payload.target,
                    text=payload.brief,
                    attachments=payload.attachments,
                    mode=payload.mode,
                    thread_references=payload.thread_references,
                ),
            )
            if isinstance(capture, AgentWriteTarget):
                assert capture.managed_actor is not None
                placement = AgentPlacement(
                    machine=payload.target.machine,
                    machine_id=capture.managed_actor.session.machine,
                    lifecycle=capture.lifecycle,
                )
        elif isinstance(payload, AgentStopAssignmentInput):
            from jarvis.actions import delegation_state, is_registered_delegation

            prior = await self._actions.action_in_component(request_id, payload.job_id)
            if (
                prior is None
                or not is_registered_delegation(prior)
                or delegation_state(prior).outcome is not None
            ):
                capture = AgentError(code="assignment_unavailable", dispatch="not_sent")
            elif prior.agent_placement.native_account is not None:
                capture = prior.agent_placement
            elif subject := delegation_state(prior).managed.subject:
                capture = prior.agent_placement.model_copy(
                    update={"stop_subject": subject.ref()}
                )
            else:
                capture = AgentError(code="assignment_unbound", dispatch="not_sent")
        elif tool_id in AGENT_WRITE_IDS and isinstance(payload, AgentTargetInput):
            capture = await self._agents.locate(tool_id, payload)
        elif isinstance(
            payload,
            AgentDelegateInput
            | AgentStartInput
            | AgentTrustGrantInput
            | AgentWorktreeRemoveInput,
        ):
            if isinstance(payload, AgentDelegateInput) and payload.after is not None:
                prior = await self._actions.action_in_component(
                    request_id, payload.after
                )
                capture = None if prior is None else followup_placement(prior)
                if capture is None:
                    capture = AgentError(code="job_not_found", dispatch="not_sent")
                else:
                    capture = await self._agents.refresh_launch_scope(capture)
            else:
                assert payload.machine is not None
                capture = await self._agents.resolve_machine(
                    payload.machine,
                    payload.profile
                    if isinstance(payload, AgentDelegateInput | AgentStartInput)
                    else None,
                    interface=payload.interface
                    if isinstance(payload, AgentDelegateInput | AgentStartInput)
                    else None,
                    fresh_assignment=payload
                    if isinstance(payload, AgentDelegateInput)
                    else None,
                )
        if (
            isinstance(payload, AgentTrustGrantInput | AgentWorktreeRemoveInput)
            and isinstance(capture, AgentPlacement)
            and capture.machine_id != payload.machineId
        ):
            capture = AgentError(
                code="machine_changed", dispatch="not_sent", machine=payload.machine
            )
        if isinstance(capture, AgentError):
            return completed_tool_result(
                {
                    "type": "Failure",
                    "error": capture.model_dump(mode="json", exclude_none=True),
                }
            )

        async def check_admitted(connection: AsyncConnection) -> None:
            if authorize is not None:
                await authorize(connection)
            if cancellation.cancelled or self._closing:
                raise AdmissionClosed("write admission stopped")

        if cancellation.cancelled or self._closing:
            return host_rejected("write_admission_stopped")
        action_id = uuid4()
        frozen = None
        prepare_attempts = 0
        prepare_seconds = 0.0
        staging = tool_id == "gmail.create_draft"
        if tool_id in WRITE_TOOL_IDS and grant is not None and authorize is not None:

            async def before_prepare() -> None:
                await authorize(None)

            try:
                limits = plan.grant(tool_id).limits
                with workspace_attempts(
                    write_rpc_limit(str(tool_id)),
                    seconds=limits.deadline_seconds,
                ) as meter:
                    async with asyncio.timeout(limits.deadline_seconds):
                        frozen = await self._workspace_writes.prepare(
                            str(tool_id),
                            payload.model_dump(mode="json"),
                            action_id=action_id,
                            grant_id=grant.grant_id,
                            account=grant.account,
                            invocation_id=lineage.invocation_id,
                            before_send=before_prepare,
                        )
                prepare_attempts, prepare_seconds = meter.attempts, meter.elapsed
                if (frozen.action_id, frozen.tool) != (
                    action_id,
                    tool_id,
                ) or not frozen.issued_by(grant):
                    raise ToolDispatchDefect(
                        "workspace preparation changed its action identity"
                    )
            except (WorkspaceError, MailFileFailure, TimeoutError) as exc:
                if staging:
                    await _discard_mail_stage(self._mail_files, action_id)
                if isinstance(exc, MailFileFailure):
                    return completed_tool_result(
                        {"type": "Failure", "error": exc.error}
                    )
                return before_entry_failure(
                    WorkspaceError("temporary")
                    if isinstance(exc, TimeoutError)
                    else exc
                )
            except BaseException:
                if staging:
                    await _discard_mail_stage(self._mail_files, action_id)
                raise

        contract = ExecutionContract(
            schema_version="jarvis.action.v2",
            tool_contract_revision=binding.spec.tool_contract_revision,
            implementation_revision=binding.implementation_revision,
            policy_revision=binding.policy_revision,
            plan_revision=plan.plan_revision,
            tool_effect=ToolEffect.Write,
            replay_policy=cast(
                Literal[ReplayPolicy.ReDispatchable, ReplayPolicy.BilledOnce],
                binding.replay_policy,
            ),
            input_digest=raw_input_digest(ParsedJson(arguments)),
            max_attempts=1
            if binding.replay_policy is ReplayPolicy.BilledOnce
            else ACTION_MAX_ATTEMPTS,
            claim_id=lineage.attempt_id,
            through_checkpoint=str(lineage.through_checkpoint),
            model_step_ordinal=lineage.ordinal,
            input_message_ids=tuple(map(str, lineage.input_ids)),
            agent_target=capture if isinstance(capture, AgentWriteTarget) else None,
            agent_placement=capture
            if isinstance(capture, AgentPlacement)
            else placement,
            workspace=frozen,
            workspace_prepare_attempts=prepare_attempts,
            workspace_prepare_seconds=prepare_seconds,
        )
        try:
            stored = await self._actions.insert(
                tool_name=tool_id,
                arguments=arguments,
                execution_contract=contract,
                origin_message_id=request_id,
                action_id=action_id,
                invocation_id=UUID(lineage.invocation_id),
                workspace_grant=grant,
                check_admitted=check_admitted,
            )
        except BaseException as exc:
            if staging and await self._actions.get(action_id) is None:
                await _discard_mail_stage(self._mail_files, action_id)
            if isinstance(exc, WorkspaceError):
                return before_entry_failure(exc)
            raise
        entry = (
            WorkspaceWriteEntry(
                frozen,
                UUID(lineage.invocation_id),
                authorize,
                prepare_attempts,
                prepare_seconds,
            )
            if frozen is not None and authorize is not None
            else None
        )
        result = await execute_recorded_action(
            self._actions,
            action_id=stored.id,
            binding=binding,
            plan=plan,
            budgets=budgets,
            source_conversation_id=self._source_conversation_id,
            presence=self._presence,
            workspace_entry=entry,
        )
        if staging and not isinstance(result, DispatchSuspended):
            await _discard_mail_stage(self._mail_files, action_id)
        self._agents.delegations.notify_changed()
        return result

    async def _publish_outcome(self, action_id: UUID) -> None:
        stored = await self._actions.get(action_id)
        if stored is not None and stored.status in {
            "succeeded",
            "failed",
            "uncertain",
            "cancelled",
        }:
            await self._actions.publish_outcomes(
                action_ids=(action_id,),
                source_conversation_id=self._source_conversation_id,
            )

    async def close(self) -> None:
        self._closing = True
        if self._effects:
            await asyncio.gather(*self._effects)
        await self._attachments.reset_scratch()

    def check_effects(self) -> bool:
        for task in tuple(self._effects):
            if task.done():
                task.result()
                self._effects.remove(task)
        return bool(self._effects)


def _existing_action_result(stored: StoredAction) -> DispatchResult:
    reference = HostRef(str(stored.id))
    recorded = action_replay_result(stored)
    if recorded is not None:
        return completed_tool_result(recorded, reference)
    if stored.status in {"queued", "executing", "uncertain"}:
        return DispatchSuspended(reference, WaitingFor.system)
    return host_rejected("action_was_cancelled", reference)


async def execute_recorded_action(
    actions: ActionStore,
    *,
    action_id: UUID,
    binding: ToolBinding[Any, Any, Any],
    plan: FrozenToolPlan,
    budgets: BudgetState,
    source_conversation_id: str,
    presence: Presence,
    workspace_entry: WorkspaceWriteEntry | None = None,
) -> DispatchResult:
    """Enter the durable position for immediate or recovered work."""
    stored = await actions.get(action_id, source_conversation_id=source_conversation_id)
    if stored is None:
        raise ToolDispatchDefect("recorded action is unavailable in the owner's scope")
    require_current_action_binding(stored, plan)
    grant = plan.grant(binding.spec.id)
    recorder = ActionPositionRecorder(
        store=actions,
        action_id=action_id,
        implementation_revision=binding.implementation_revision,
        max_external_attempts=grant.limits.max_attempts,
        source_conversation_id=source_conversation_id,
        on_entry=presence.enter_effect,
        workspace_entry=workspace_entry,
    )
    try:
        result = await ToolExecutor.execute(
            binding,
            ParsedJson(stored.arguments),
            ExecutionContext(
                plan=plan,
                grant=grant,
                catalog_view=plan.catalog_view,
                position=recorder.position,
                recorder=recorder,
                effect_id=EffectId(str(action_id)),
                budgets=budgets,
                principal=Principal("jarvis-owner"),
                scope=Scope("recorded-action"),
                cancellation=CancellationToken(),
                telemetry=NoTelemetry(),
            ),
        )
    except RecoveryRequired:
        return DispatchSuspended(HostRef(str(action_id)), WaitingFor.system)
    finally:
        presence.leave_effect()
    return completed_tool_result(result, HostRef(str(action_id)))


# These are the durable actions with an original settlement path below.
RECOVERABLE_ACTION_IDS = WRITE_TOOL_IDS.union(
    AGENT_WRITE_IDS, LOCAL_RETRY_ACTION_IDS, WORK_MUTATION_IDS, LIBRARY_MUTATION_IDS
)


class ActionRecovery:
    """Bounded action recovery using only each tool's exact evidence procedure."""

    def __init__(
        self,
        *,
        actions: ActionStore,
        work: WorkStore,
        library: LibraryStore,
        attachments: AttachmentStore,
        mail_files: MailFiles,
        plan: FrozenToolPlan,
        source_conversation_id: str,
        delegation_changed: Callable[[], None],
        presence: Presence,
    ) -> None:
        self._actions = actions
        self._work = work
        self._library = library
        self._nexus_retries: dict[UUID, datetime] = {}
        self._attachments = attachments
        self._mail_files = mail_files
        self._plan = plan
        self._source_conversation_id = source_conversation_id
        self._delegation_changed = delegation_changed
        self._presence = presence

    @property
    def retry_at(self) -> datetime | None:
        return min(
            (
                v
                for v in (*self._nexus_retries.values(), self.home_retry_at)
                if v is not None
            ),
            default=None,
        )

    @property
    def home_retry_at(self) -> datetime | None:
        return self._library.home_retry_at

    async def recover(self, *, allow_queued_execution: bool = True) -> int:
        if type(allow_queued_execution) is not bool:
            raise ValueError("queued recovery selection must be boolean")
        recovered: set[UUID] = set()
        while candidates := await self._actions.recovery_candidates(
            source_conversation_id=self._source_conversation_id,
            include_queued=allow_queued_execution,
            limit=100,
        ):
            changed = False
            for candidate in candidates:
                await self.recover_action(
                    candidate.id,
                    allow_queued_execution=allow_queued_execution,
                )
                current = await self._require(candidate.id)
                if current != candidate:
                    changed = True
                    recovered.add(candidate.id)
            if not allow_queued_execution or not changed:
                break
        while terminals := await self._actions.unreported_terminal(
            source_conversation_id=self._source_conversation_id, limit=100
        ):
            groups: dict[str, list[StoredAction]] = {}
            for terminal in terminals:
                groups.setdefault(terminal.execution_contract.claim_id, []).append(
                    terminal
                )
            for group in groups.values():
                ordered = sorted(
                    group,
                    key=lambda value: value.execution_contract.model_step_ordinal,
                )
                published = await self._actions.publish_outcomes(
                    action_ids=tuple(value.id for value in ordered),
                    source_conversation_id=self._source_conversation_id,
                )
                recovered.update(
                    value.id
                    for value, receipt in zip(ordered, published, strict=True)
                    if receipt.inserted
                )
        return len(recovered) + await self._library.recover_home()

    async def recover_action(
        self,
        action_id: UUID,
        *,
        allow_queued_execution: bool,
    ) -> None:
        """Settle one recorded action without sweeping unrelated work."""
        stored = await self._require(action_id)
        if retired_worker_action(stored):
            raise RuntimeError("retired unfinished worker action blocks activation")
        if (frozen := stored.workspace_effect) is not None:
            if stored.status == "executing":
                stored = await self._actions.mark_workspace_uncertain(stored.id)
                await self._repair_drive_custody(stored)
            elif stored.status == "queued":
                if not allow_queued_execution:
                    return
                await self._actions.cancel_nonexecuting(
                    action_id=stored.id,
                    result={
                        "type": "workspace_cancelled_v1",
                        "reason_code": "fresh_invocation_required",
                    },
                )
            if isinstance(frozen.effect, FrozenCompose):
                await _discard_mail_stage(self._mail_files, stored.id)
            return
        if (
            stored.status == "executing"
            and stored.tool_name not in RECOVERABLE_ACTION_IDS
        ):
            raise RuntimeError(
                "entered action has no supported reconciliation procedure"
            )
        if (
            stored.execution_contract.replay_policy is ReplayPolicy.BilledOnce
            and stored.status == "executing"
        ):
            # Reporting an entered one-shot command never requires the new
            # deployment to retain its old executable/profile configuration.
            await self._actions.reconcile_agent_receipt(stored.id)
            return
        binding = self._binding(stored)
        if (
            stored.tool_name in WORK_MUTATION_IDS
            or stored.tool_name in LIBRARY_MUTATION_IDS
        ):
            if not allow_queued_execution:
                return
            now = datetime.now(UTC)
            retry = self._nexus_retries.get(stored.id)
            if retry is not None and retry > now:
                return
            self._nexus_retries.pop(stored.id, None)
            if stored.status == "queued":
                await self._execute(stored.id, binding)
                stored = await self._require(stored.id)
                if stored.status == "executing":
                    self._nexus_retries[stored.id] = now + timedelta(seconds=60)
            elif stored.status == "executing":
                request = binding.spec.input_type.model_validate(stored.arguments)
                try:
                    store = (
                        self._library
                        if stored.tool_name in LIBRARY_MUTATION_IDS
                        else self._work
                    )
                    await store.mutate(stored.id, stored.tool_name, request.arguments)
                except (WorkRecoveryRequired, LibraryPending):
                    self._nexus_retries[stored.id] = now + timedelta(seconds=60)
            return
        maximum_transitions = stored.execution_contract.max_attempts * 2 + 1
        for _ in range(maximum_transitions):
            current = await self._require(stored.id)
            if current.status in {"succeeded", "failed", "uncertain", "cancelled"}:
                return
            if current.execution_contract.replay_policy is ReplayPolicy.BilledOnce:
                if current.status == "queued" and current.attempts == 0:
                    if not allow_queued_execution:
                        return
                    if not await self._execute(current.id, binding):
                        return
                else:
                    await self._actions.reconcile_agent_receipt(current.id)
                continue
            if current.tool_name in LOCAL_RETRY_ACTION_IDS:
                if action_replay_result(current) is not None:
                    return
                if current.status == "executing":
                    if current.attempts >= current.execution_contract.max_attempts:
                        await self._actions.fail_exhausted_local_action(current.id)
                        continue
                    if not allow_queued_execution:
                        return
                    await self._actions.requeue_local_action(current.id)
                if not allow_queued_execution:
                    return
                if not await self._execute(current.id, binding):
                    return
                continue
            raise RuntimeError("action has no supported recovery procedure")
        current = await self._require(stored.id)
        if current.status not in {"succeeded", "failed", "uncertain", "cancelled"}:
            raise RuntimeError("bounded action recovery did not reach a safe state")

    async def _execute(
        self, action_id: UUID, binding: ToolBinding[Any, Any, Any]
    ) -> bool:
        """Return false when current admission leaves the action queued."""
        result = await execute_recorded_action(
            self._actions,
            action_id=action_id,
            binding=binding,
            plan=self._plan,
            budgets=ExactToolBudgetFactory().create(self._plan),
            source_conversation_id=self._source_conversation_id,
            presence=self._presence,
        )
        self._delegation_changed()
        return (
            not isinstance(result, DispatchSuspended)
            or (await self._require(action_id)).status != "queued"
        )

    def _binding(self, stored: StoredAction) -> ToolBinding[Any, Any, Any]:
        return require_current_action_binding(stored, self._plan)

    async def recover_staged_files(self) -> None:
        for pending in await self._attachments.pending():
            if pending.filing_action_id is not None and pending.state in {
                "filing",
                "created",
            }:
                await self._repair_drive_custody(
                    await self._require(pending.filing_action_id)
                )

    async def _repair_drive_custody(self, stored: StoredAction) -> None:
        frozen = stored.current_execution_contract.workspace
        if frozen is None or (source := submission_source_id(frozen)) is None:
            return
        row = await self._attachments.inspect(source)
        if row is None or row.state not in {"created", "filing"}:
            return
        if stored.status == "uncertain":
            await self._attachments.mark_uncertain(source, stored.id)
            return
        if stored.status != "succeeded":
            return
        result = action_replay_result(stored)
        if result is not None and result["type"] == "Success":
            receipt = validate_workspace_receipt(stored, result["value"])
            if isinstance(receipt, DriveWriteReceipt):
                await self._attachments.acknowledge(
                    source, stored.id, receipt.subject, receipt.file_id
                )
                if receipt.verification == "verified":
                    await self._attachments.verify(source, stored.id, recovered=True)

    async def _require(self, action_id: UUID) -> StoredAction:
        stored = await self._actions.get(
            action_id, source_conversation_id=self._source_conversation_id
        )
        if stored is None:
            raise RuntimeError("recovering action is unavailable in the owner's scope")
        return stored


def require_current_action_binding(
    stored: StoredAction,
    plan: FrozenToolPlan,
) -> ToolBinding[Any, Any, Any]:
    """Revalidate one immutable stored invocation against the current plan."""

    if retired_worker_action(stored):
        raise RuntimeError("archived worker action has no current binding")
    try:
        binding = plan.catalog_view.binding(stored.tool_name)
        plan.grant(stored.tool_name)
        binding.spec.input_type.model_validate(stored.arguments)
    except (KeyError, ValueError) as exc:
        raise RuntimeError("stored action tool is no longer selectable") from exc
    contract = stored.current_execution_contract
    if (
        binding.spec.effect is not ToolEffect.Write
        or binding.spec.tool_contract_revision != contract.tool_contract_revision
        or binding.implementation_revision != contract.implementation_revision
        or binding.policy_revision != contract.policy_revision
        or plan.plan_revision != contract.plan_revision
        or binding.replay_policy is not contract.replay_policy
        or raw_input_digest(ParsedJson(stored.arguments)) != contract.input_digest
    ):
        raise RuntimeError("stored action execution contract is incompatible")
    return binding


async def _discard_mail_stage(mail_files: MailFiles, action_id: UUID) -> None:
    try:
        await mail_files.discard(action_id)
    except OSError:
        LOGGER.warning("gmail stage cleanup deferred for %s", action_id)


__all__ = [
    "RECOVERABLE_ACTION_IDS",
    "ActionRecovery",
    "NoTelemetry",
    "WriteToolDispatcher",
    "require_current_action_binding",
]
