"""Fixed skid subprocesses, private captured refs, and durable observation."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import unicodedata
from contextlib import AsyncExitStack
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Never, TypeGuard, cast
from uuid import UUID, uuid4

from llm_tools import (
    DeclaredToolFailure,
    ExecutionContext,
    HandlerSuccess,
    ToolId,
)
from pydantic import BaseModel

from jarvis._json import decode_json
from jarvis.agent_tools import (
    AGENT_CALL_SECONDS,
    AGENT_CONTROL_LIMIT_BYTES,
    AGENT_FEEDBACK_SECONDS,
    AGENT_INFO_LIMIT_BYTES,
    AGENT_INVENTORY_LIMIT_BYTES,
    AGENT_MANAGED_WRITES,
    AGENT_REVIEW_LIMIT_BYTES,
    AGENT_UPLOAD_SECONDS,
    AGENT_WRITE_SECONDS,
    FRESH_CONTEXT_CAPABILITY,
    JOB_ANSWER_BYTES,
    MCP_CALLBACK_OPERATIONS,
    NATIVE_ASSIGNMENT_INPUT_BYTES,
    SIDE_CHAT_CAPABILITY,
    SIDE_CHAT_OPERATION,
    TASK_REFERENCES_CAPABILITY,
    THREAD_REFERENCES_CAPABILITY,
    AccountAttention,
    AgentActionArgument,
    AgentActionEvidence,
    AgentActionInput,
    AgentAnswerInput,
    AgentCloseInput,
    AgentCloseReceipt,
    AgentCloseResult,
    AgentControlResult,
    AgentConversationInput,
    AgentConversationsInput,
    AgentConversationsResult,
    AgentDelegateInput,
    AgentDelegateReceipt,
    AgentDraftEditInput,
    AgentDraftEditResult,
    AgentError,
    AgentFeedbackInput,
    AgentFeedbackResult,
    AgentInfoInput,
    AgentInfoResult,
    AgentInputHistoryInput,
    AgentInputHistoryResult,
    AgentKeysInput,
    AgentLabel,
    AgentLifecycleInput,
    AgentLifecycleReceipt,
    AgentListInput,
    AgentListResult,
    AgentManagedResult,
    AgentManagedView,
    AgentObservation,
    AgentObserveInput,
    AgentPeerResult,
    AgentPlacement,
    AgentProfileResult,
    AgentProfileUnavailable,
    AgentReadInput,
    AgentReadResult,
    AgentReadView,
    AgentSendInput,
    AgentSessionResult,
    AgentStartInput,
    AgentStartResult,
    AgentStopAssignmentInput,
    AgentStopAssignmentReceipt,
    AgentStopInput,
    AgentTarget,
    AgentTargetInput,
    AgentTextInput,
    AgentThreadReference,
    AgentTriageInput,
    AgentTrustGrantInput,
    AgentTrustInspectInput,
    AgentTrustInspection,
    AgentTrustResult,
    AgentWaitInput,
    AgentWaitResult,
    AgentWorkInspectInput,
    AgentWorkInspectResult,
    AgentWorkspaceReferenceInput,
    AgentWorkspaceReferenceResult,
    AgentWorktreeRemovalInput,
    AgentWorktreeRemovalReceipt,
    AgentWorktreeRemoveInput,
    AgentWorktreesResult,
    AgentWriteResult,
    AgentWriteTarget,
    ApprovalRequest,
    ConversationLifecycle,
    FieldsReply,
    ManagedStopEvidence,
    ManagedSubject,
    MessageReply,
    NativeResearchGrant,
    NativeResultRead,
    ObservedSession,
    OptionReply,
    QuestionRequest,
    SavedConversationAddress,
    SavedConversationsInput,
    SavedConversationsPage,
    TerminalStatus,
    WireAnswerReceipt,
    WireCloseReport,
    WireConversationSearch,
    WireDraftEditResult,
    WireFailure,
    WireFeedbackResult,
    WireFleetStatus,
    WireInputHistory,
    WireInventory,
    WireLifecycleAuthority,
    WireManagedLaunch,
    WireManagedReceipt,
    WireMessageAnswerReceipt,
    WireNativeLaunch,
    WireOrchestrationAck,
    WireOrchestrationPage,
    WireOrchestrationReceipt,
    WireOrchestrationResult,
    WireOrchestrationStart,
    WireOrchestrationStop,
    WireOrchestrationWait,
    WirePromptOffer,
    WireReadResult,
    WireSideChatReceipt,
    WireStartResult,
    WireTrustInspection,
    WireTrustReceipt,
    WireWorkInspectionPage,
    WireWorkspaceReference,
    WireWorktrees,
    agent_implementation,
    validate_stored_agent_evidence,
)
from jarvis.delegation import Delegations
from jarvis.mcp_callbacks import McpCallbacks
from jarvis.workspace_mcp import WorkspaceError

if TYPE_CHECKING:
    from jarvis.actions import ActionStore, StoredAction
    from jarvis.attachments import AttachmentStore


class AgentOutcomeUnknown(RuntimeError):
    """An entered one-shot command has no replay-safe absence proof."""


AgentReceiptInput = (
    AgentStartInput
    | AgentStopAssignmentInput
    | AgentTargetInput
    | AgentTrustGrantInput
    | AgentLifecycleInput
    | AgentTriageInput
    | AgentWorktreeRemoveInput
)

type AgentReceipt = (
    AgentStopAssignmentReceipt
    | AgentStartResult
    | AgentControlResult
    | AgentCloseResult
    | AgentManagedResult
    | AgentTrustResult
    | AgentWorktreeRemovalReceipt
    | AgentLifecycleReceipt
    | AgentDraftEditResult
    | AgentFeedbackResult
    | AgentError
)


def settled_agent_receipt(value: AgentReceipt | None) -> TypeGuard[AgentReceipt]:
    if isinstance(value, AgentManagedResult):
        return value.questionId is not None or value.state not in {
            "claimed",
            "recorded",
            "writing",
            "unknown",
        }
    if isinstance(value, AgentTrustResult | AgentWorktreeRemovalReceipt):
        return value.state != "unknown"
    return value is not None


def classify_agent_receipt(
    operation: str,
    value: AgentReceiptInput,
    observed: AgentObservation | None,
    *,
    capture: AgentWriteTarget | None = None,
    action_id: UUID,
    placement: AgentPlacement | None = None,
    launch_id: UUID | None = None,
    expected_account: str | None = None,
) -> AgentReceipt | None:
    """Project owned evidence; None is unresolved, invalid owned data is a defect."""
    if operation == "start":
        if not isinstance(value, AgentStartInput):
            raise ValueError("foreign launch input")
    elif operation == "stop_assignment":
        if not isinstance(value, AgentStopAssignmentInput):
            raise ValueError("foreign assignment stop input")
        if observed is not None and not isinstance(
            observed, WireFailure | ManagedStopEvidence
        ):
            raise ValueError("assignment stop lacks a scoped receipt")
    elif operation == "trust_grant":
        if not isinstance(value, AgentTrustGrantInput):
            raise ValueError("foreign workspace grant input")
    elif operation in {"lifecycle", "triage"}:
        if not isinstance(value, AgentLifecycleInput | AgentTriageInput):
            raise ValueError("foreign saved conversation input")
    elif operation == "worktree_remove":
        if not isinstance(value, AgentWorktreeRemoveInput):
            raise ValueError("foreign worktree removal input")
    elif operation == "draft_edit":
        if not isinstance(value, AgentDraftEditInput):
            raise ValueError("foreign draft edit input")
    elif operation == "feedback":
        if not isinstance(value, AgentFeedbackInput):
            raise ValueError("foreign feedback input")
    elif operation in AGENT_MANAGED_WRITES | {"text", "keys", "stop", "close"}:
        if not isinstance(value, AgentTargetInput) or (
            operation == "close" and not isinstance(value, AgentCloseInput)
        ):
            raise ValueError("foreign control input")
    else:
        raise ValueError("unknown receipt operation")
    if observed is None:
        return None
    if isinstance(observed, ManagedStopEvidence):
        if isinstance(value, AgentStopAssignmentInput):
            stop_subject = placement.stop_subject if placement is not None else None
            if (
                not stop_subject
                or observed.selected != stop_subject
                or observed.key.id != str(action_id)
                or observed.key.storeIncarnation
                != ManagedSubject.parse(stop_subject).root.key.storeIncarnation
            ):
                raise ValueError("stop changed its assigned job, subject or key")
            receipt = observed.receipt
            return AgentStopAssignmentReceipt(
                job_id=value.job_id,
                action_id=action_id,
                subject=stop_subject,
                state=receipt.kind,
                reason=receipt.reason,
                offeredScope=receipt.offeredScope.ref()
                if receipt.offeredScope
                else None,
            )
        if (
            operation != "stop"
            or not isinstance(value, AgentStopInput)
            or observed.selected != value.scope
            or capture is None
            or not capture.lifecycle
            or str(action_id) != observed.key.id
            or capture.lifecycle.storeIncarnation != observed.key.storeIncarnation
        ):
            raise ValueError("stop differs from its selected scope and operation")
        stop = observed.receipt
        return AgentControlResult(
            target=value.target,
            method="managed",
            outcome="observed",
            stopScope=observed.selected,
            stopState=stop.kind,
            reason=stop.reason,
            offeredScope=stop.offeredScope.ref() if stop.offeredScope else None,
            affected=tuple(scope.ref() for scope in (stop.affected or ())),
        )
    if isinstance(observed, WireOrchestrationStart):
        if (
            operation != "start"
            or not isinstance(value, AgentStartInput)
            or observed.root.kind != "launch_only"
        ):
            raise ValueError("standalone birth returned another assignment")
        birth = observed.root.launch
        r = birth.receipt
        owner = placement.lifecycle if placement is not None else None
        # A consent-bound key and account are verified before staging the receipt.
        if launch_id is None and value.trustActionId is None:
            launch_id = action_id
        if (
            owner is None
            or r.operation.storeIncarnation != owner.storeIncarnation
            or (launch_id is not None and r.operation.id != str(launch_id))
            or (
                r.target is not None
                and (r.target.address.host, r.target.address.enrollment)
                != (owner.host, owner.enrollment)
            )
            or (
                birth.saved is not None
                and expected_account is not None
                and birth.saved.conversation.account != expected_account
            )
        ):
            raise ValueError("birth changed its assigned host, operation or account")
        if r.phase not in ("opened", "refused", "canceled") and birth.saved is None:
            return None
        return AgentStartResult(
            machine=value.machine,
            captured=birth.saved is not None,
            creation="created" if birth.saved else "not_sent",
            saved=birth.saved.ref() if birth.saved else None,
            live=r.target.ref() if r.target else None,
            operation=r.operation.key(),
            phase=r.phase,
            failure=r.reason,
        )
    if isinstance(observed, WireOrchestrationReceipt):
        if (
            operation != "send"
            or not isinstance(value, AgentSendInput)
            or capture is None
            or capture.input_subject(action_id) != observed.subject
        ):
            raise ValueError("managed admission changed the reserved subject")
        if observed.admission.kind == "uncertain":
            return None
        return observed.for_action(value.target, action_id)
    if isinstance(observed, WireFailure):
        if observed.actionId not in {None, action_id}:
            raise ValueError("failure changed its action id")
        if observed.dispatch == "unknown":
            return None
        return AgentError(
            code=observed.code,
            dispatch="not_sent",
            target=value.target if isinstance(value, AgentTargetInput) else None,
            machine=value.machine if isinstance(value, AgentTrustGrantInput) else None,
        )
    if isinstance(observed, AgentDraftEditResult):
        if (
            operation != "draft_edit"
            or not isinstance(value, AgentDraftEditInput)
            or capture is None
            or capture.target != value.target
            or not value.matches_session(capture.managed_actor, capture.managed_epoch)
            or observed.actionId != action_id
            or not observed.matches(value)
        ):
            raise ValueError("draft edit receipt differs from its capture")
        return observed
    if isinstance(observed, WireFeedbackResult):
        if (
            operation != "feedback"
            or not isinstance(value, AgentFeedbackInput)
            or capture is None
            or capture.target != value.target
            or not value.matches_session(capture.managed_actor, capture.managed_epoch)
            or not observed.matches(value)
        ):
            raise ValueError("feedback receipt differs from its capture")
        return AgentFeedbackResult(
            target=value.target,
            output=value.output,
            conversation=observed.conversation,
            epoch=observed.epoch,
            includeProviderLogs=observed.includeProviderLogs,
        )
    if isinstance(observed, WireTrustReceipt):
        if (
            operation != "trust_grant"
            or not isinstance(value, AgentTrustGrantInput)
            or not observed.matches(value, action_id)
        ):
            raise ValueError(
                "workspace grant receipt differs from the original decision"
            )
        return AgentTrustResult(
            actionId=action_id,
            decisionId=observed.id,
            machine=value.machine,
            machineId=value.machineId,
            target=value.target,
            state=observed.state,
            reason=observed.reason,
            trustedBy=observed.trustedBy,
        )
    if isinstance(observed, AgentLifecycleReceipt):
        if (
            operation not in {"lifecycle", "triage"}
            or not isinstance(value, AgentLifecycleInput | AgentTriageInput)
            or not observed.matches(value, action_id)
        ):
            raise ValueError("saved conversation receipt differs from its action")
        return observed
    if isinstance(observed, AgentWorktreeRemovalReceipt):
        if operation != "worktree_remove" or observed.actionId != action_id:
            raise ValueError("worktree removal receipt differs from its action")
        return observed
    if isinstance(observed, WireSideChatReceipt):
        source = observed.sideChatFrom
        if (
            operation != "action"
            or not isinstance(value, AgentActionInput)
            or value.operation != SIDE_CHAT_OPERATION
            or observed.asideId != action_id
            or capture is None
            or value.target != capture.target
            or source.target != capture.managed_actor
            or source.epoch != capture.managed_epoch
            or source.epoch != value.epoch
            or source.throughTurn != value.targetId
            or source.environmentId != capture.managed_environment_id
        ):
            raise ValueError("side chat receipt differs from its capture")
        return AgentManagedResult(
            actionId=action_id,
            target=value.target,
            state=(
                "applied"
                if observed.handle is not None
                else "refused"
                if observed.state == "refused"
                else "unknown"
            ),
            child=None
            if observed.handle is None
            else AgentTarget(machine=value.target.machine, handle=observed.handle),
            childEpoch=observed.readyEpoch,
            reason=observed.reason,
        )
    if isinstance(observed, WireAnswerReceipt | WireMessageAnswerReceipt):
        if (
            operation != "answer"
            or not isinstance(value, AgentAnswerInput)
            or capture is None
            or capture.managed_actor is None
            or value.target != capture.target
            or value.epoch != str(capture.managed_epoch)
        ):
            raise ValueError("answer receipt differs from its capture")
        if isinstance(observed, WireAnswerReceipt):
            if (
                value.is_message
                or observed.handle != value.handle
                or observed.action != str(action_id)
            ):
                raise ValueError("foreign request receipt")
            return AgentManagedResult(
                actionId=action_id,
                target=value.target,
                state=observed.state,
                requestHandle=observed.handle,
                requestReceipt=observed,
                reason=observed.reason,
            )
        if (
            not value.is_message
            or observed.epoch != value.epoch
            or observed.questionId != value.handle
            or observed.actionId != str(action_id)
            or (
                observed.winnerActionId == str(action_id)
                and (
                    (
                        isinstance(value.answer, MessageReply)
                        and observed.state == "dismissed"
                    )
                    or (
                        not isinstance(value.answer, MessageReply)
                        and observed.state
                        in {"queued", "sent", "superseded", "removed"}
                    )
                )
            )
        ):
            raise ValueError("foreign message question receipt")
        return AgentManagedResult(
            actionId=action_id,
            target=value.target,
            state=observed.state,
            questionId=observed.questionId,
            winnerActionId=None
            if observed.winnerActionId is None
            else UUID(observed.winnerActionId),
            attachments=observed.attachments
            if isinstance(value.answer, MessageReply)
            and any(field.attachments for field in value.answer.fields)
            and observed.state == "sent"
            and observed.winnerActionId == str(action_id)
            else None,
            actualRoot=observed.actualRoot,
            acceptedItem=observed.acceptedItem,
            reason=observed.reason,
        )
    if isinstance(observed, WireManagedReceipt):
        if (
            capture is None
            or capture.managed_actor is None
            or not isinstance(value, AgentTargetInput)
            or observed.epoch != capture.managed_epoch
            or value.target != capture.target
        ):
            raise ValueError("managed receipt differs from its capture")
        if observed.actionId != action_id or observed.target != capture.managed_actor:
            raise ValueError("managed receipt changed action id or actor")
        if (
            operation != "action"
            or not isinstance(value, AgentActionInput)
            or value.operation == SIDE_CHAT_OPERATION
        ):
            raise ValueError("foreign typed action receipt")
        if observed.state in {"accepted", "steered"} or (
            observed.state == "queued" and value.operation != "goal.clear"
        ):
            raise ValueError("receipt differs from requested delivery mode")
        return AgentManagedResult(
            actionId=action_id,
            target=value.target,
            state=observed.state,
            actualRoot=observed.actualRoot,
            acceptedItem=observed.acceptedItem,
            nativeId=observed.nativeId,
            savedForkRoot=observed.savedForkRoot,
            attachments=observed.attachments
            if observed.state == "applied" and value.operation == "queue.edit"
            else None,
            reason=observed.reason,
        )
    if isinstance(observed, WireStartResult):
        if operation != "start" or not isinstance(value, AgentStartInput):
            raise ValueError("foreign launch receipt")
        if placement is None or observed.machine != placement.machine_id:
            raise ValueError("launch receipt differs from captured machine")
        projected = AgentStartResult(
            machine=observed.label,
            target=None
            if observed.handle is None
            else AgentTarget(machine=observed.label, handle=observed.handle),
            captured=observed.target is not None,
            creation=observed.creation,
            failure=None if observed.failure is None else observed.failure.code,
            attention=None
            if observed.attention is None
            else AccountAttention.model_validate(observed.attention.model_dump()),
        )
        if observed.creation == "unknown":
            return None
        if observed.creation != "created" or observed.failure is not None:
            return AgentError(
                code="launch_incomplete"
                if observed.failure is None
                else observed.failure.code,
                dispatch="sent" if observed.creation == "created" else "not_sent",
                launch=projected,
            )
        return projected
    if isinstance(observed, AgentCloseReceipt):
        if operation != "close" or not isinstance(value, AgentCloseInput):
            raise ValueError("foreign close receipt")
        if observed.requestRef is not None and (
            capture is None
            or capture.target != value.target
            or observed.requestRef != capture.ref
        ):
            raise ValueError("close receipt differs from its captured target")
        if value.terminal_only and observed.interrupt != "not_sent":
            raise ValueError("terminal-only closure contains interruption")
        if observed.terminal == "unknown" or (
            observed.interrupt == "unknown"
            and not (
                observed.operation
                and observed.terminal == "closed"
                and observed.failure
            )
        ):
            return None
        closed = AgentCloseResult(
            target=value.target,
            interrupt=observed.interrupt,
            terminal=observed.terminal,
        )
        # A default close without a key is complete when the CLI confirms the
        # captured lifetime. Older flat receipts have no such attestation.
        complete = observed.terminal == "closed" and (
            value.terminal_only
            or observed.interrupt == "written"
            or observed.requestRef is not None
        )
        if observed.failure or not complete:
            applied = observed.interrupt == "written" or observed.terminal == "closed"
            if (
                not applied
                and observed.failure
                and observed.failure.dispatch == "unknown"
            ):
                return None
            return AgentError(
                code=observed.failure.code if observed.failure else "close_incomplete",
                dispatch="sent" if applied else "not_sent",
                target=value.target,
                close=closed,
            )
        return closed
    if operation not in {"text", "keys", "stop"} or not isinstance(
        value, AgentTargetInput
    ):
        raise ValueError("foreign write receipt")
    if observed.outcome == "unknown":
        return None
    return AgentControlResult(
        target=value.target, method=observed.method, outcome=observed.outcome
    )


async def _read(stream: asyncio.StreamReader, limit: int) -> bytes:
    data = bytearray()
    while chunk := await stream.read(65_536):
        data.extend(chunk)
        if len(data) > limit:
            raise ValueError("skid output exceeds its limit")
    return bytes(data)


def _closed_json(raw: bytes) -> object:
    try:
        return decode_json(
            raw.decode("utf-8"),
            duplicate="duplicate envelope field",
            constant="non-json constant",
            parse_float=Decimal,
        )
    except RecursionError as exc:
        raise ValueError("skid reply exceeds JSON nesting limit") from exc


def decode_agent_reply[T: BaseModel](raw: bytes, model: type[T]) -> T | WireFailure:
    decoded = _closed_json(raw)
    if not isinstance(decoded, dict):
        raise ValueError("invalid skid envelope")
    value = cast(dict[str, object], decoded)
    if type(value.get("ok")) is not bool:
        raise ValueError("invalid skid envelope")
    if model is WireCloseReport and "operation" in value:
        return model.model_validate(value)
    if value["ok"] and set(value) == {"ok", "result"}:
        return model.model_validate(value["result"], context="skid-wire")
    if not value["ok"] and set(value) == {"ok", "error"}:
        error = WireFailure.model_validate(value["error"])
        if model in (
            WireOrchestrationAck,
            WireOrchestrationPage,
            WireOrchestrationResult,
            WireOrchestrationWait,
            WireOrchestrationStart,
            WireOrchestrationStop,
            WireOrchestrationReceipt,
        ):
            if error.model_fields_set - {"code", "dispatch", "ref"} or (
                error.dispatch == "unknown" and error.ref is None
            ):
                raise ValueError("invalid managed error")
        return error
    raise ValueError("invalid skid envelope")


def _session(machine: AgentLabel, value: object) -> AgentSessionResult:
    from jarvis.agent_tools import AgentTerminal

    row = AgentTerminal.model_validate(value)
    return AgentSessionResult(
        target=AgentTarget(machine=machine, handle=row.terminalHandle),
        name=row.name,
        provider=None if row.agent is None else row.agent.provider,
        profile=None if row.agent is None else row.agent.profile,
        open=row.open_kind,
        group=row.group,
        cwd=row.cwd,
        status=TerminalStatus.model_validate(row.terminalStatus.model_dump()),
    )


def _output(target: AgentTarget, value: WireReadResult) -> AgentReadResult:
    return AgentReadResult(
        target=target,
        text=value.text,
        source=value.source,
        scope=value.scope,
        truncated=value.truncated,
    )


class AgentController:
    def __init__(
        self,
        *,
        cli_path: Path,
        state_directory: Path,
        actions: ActionStore,
        source_conversation_id: str,
        attachments: AttachmentStore,
        native_research_grant: NativeResearchGrant | None = None,
    ) -> None:
        if not cli_path.is_absolute() or not state_directory.is_absolute():
            raise ValueError("agent CLI and installed state directory must be absolute")
        self.cli_path = cli_path
        self.state_directory = state_directory
        self._actions = actions
        self._attachments = attachments
        self.native_research_grant = native_research_grant
        self.mcp_callbacks = McpCallbacks()
        self.source_conversation_id = source_conversation_id
        self.delegations = Delegations(self, actions, source_conversation_id)

    async def call[T: BaseModel](
        self,
        argv: list[str],
        model: type[T],
        *,
        text: str | None = None,
        write: bool = False,
        inventory: bool = False,
        deadline_seconds: float = AGENT_CALL_SECONDS,
    ) -> T | WireFailure:
        state = ["--config", str(self.state_directory)]
        fleet_status = argv == ["status"]
        arguments = [*argv, *state] if fleet_status else [*state, *argv]
        try:
            process = await asyncio.create_subprocess_exec(
                str(self.cli_path),
                *arguments,
                "--json",
                stdin=asyncio.subprocess.PIPE
                if text is not None
                else asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                env={"PATH": "/usr/bin:/bin"},
            )
        except OSError:
            return WireFailure(code="unavailable", dispatch="not_sent")
        stdout_task: asyncio.Task[bytes] | None = None
        try:
            async with asyncio.timeout(deadline_seconds):
                assert process.stdout is not None
                stdout_task = asyncio.create_task(
                    _read(
                        process.stdout,
                        6 * JOB_ANSWER_BYTES + 4096
                        if argv[0] == "result"
                        else AGENT_INFO_LIMIT_BYTES
                        if argv[0] == "info"
                        else AGENT_REVIEW_LIMIT_BYTES
                        if argv[0]
                        in {
                            "action",
                            "answer",
                            "conversations",
                            "draft-edit",
                            "input-history",
                            "read",
                            "wait",
                            "send",
                            "workspace-reference",
                            "worktrees",
                        }
                        else AGENT_INVENTORY_LIMIT_BYTES
                        if inventory
                        else AGENT_CONTROL_LIMIT_BYTES,
                    )
                )
                if text is not None:
                    assert process.stdin is not None
                    try:
                        process.stdin.write(text.encode("utf-8"))
                        await process.stdin.drain()
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    finally:
                        process.stdin.close()
                raw = await stdout_task
                if fleet_status:
                    if await process.wait() != 0:
                        return WireFailure(code="unavailable", dispatch="not_sent")
                    return model.model_validate(_closed_json(raw))
                return decode_agent_reply(raw, model)
        except (TimeoutError, ValueError, OSError) as exc:
            if write:
                raise AgentOutcomeUnknown(
                    "write outcome unknown; not replayed"
                ) from exc
            if isinstance(exc, ValueError) and model in (
                NativeResultRead,
                WireNativeLaunch,
            ):
                return WireFailure(code="native_protocol_invalid", dispatch="unknown")
            return WireFailure(code="unavailable", dispatch="not_sent")
        finally:
            if process.returncode is None:
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
                try:
                    async with asyncio.timeout(0.5):
                        await process.wait()
                except TimeoutError:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
                    await process.wait()
            if stdout_task is not None:
                if not stdout_task.done():
                    stdout_task.cancel()
                await asyncio.gather(stdout_task, return_exceptions=True)

    @staticmethod
    def _effect_id(context: ExecutionContext) -> UUID:
        if context.effect_id is None or context.position != context.effect_id:
            raise RuntimeError("agent Write requires its durable action position")
        return UUID(str(context.effect_id))

    async def _stage(
        self,
        context: ExecutionContext,
        observed: AgentObservation,
    ) -> None:
        task = asyncio.create_task(
            self._actions.stage_agent_control(
                action_id=self._effect_id(context),
                evidence=AgentActionEvidence(observed=observed),
            )
        )
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            await task
            raise

    async def locate(
        self, tool_id: ToolId, value: AgentTargetInput
    ) -> AgentWriteTarget | AgentError:
        target = value.target

        def refused(code: str) -> AgentError:
            return AgentError(code=code, dispatch="not_sent", target=target)

        observed = await self.call(
            ["info", target.handle, "--machine", target.machine], ObservedSession
        )
        if isinstance(observed, WireFailure):
            return refused(observed.code)
        if (
            observed.label != target.machine
            or observed.session.terminalHandle != target.handle
        ):
            return refused("SessionIdentityMismatch")
        if observed.session.open_kind == "external":
            return refused("SessionObservationOnly")
        if observed.session.open_kind == "unsupported":
            return refused("SessionUnsupported")
        if (
            tool_id in {"agent.text", "agent.keys", "agent.stop", "agent.close"}
            and observed.session.agent is not None
            and observed.session.agent.provider == "Antigravity"
            and await self._actions.live_native_assignment(
                observed.session.ref, source_conversation_id=self.source_conversation_id
            )
        ):
            return refused("native_assignment_requires_scoped_control")
        view = observed.managed
        if view is not None and not observed.matches_managed_actor():
            return refused("ReviewStale")
        managed = view is not None and "managed-orchestration/1" in view.capabilities
        if tool_id.removeprefix("agent.") in AGENT_MANAGED_WRITES | {
            "draft_edit",
            "feedback",
        }:
            if not managed or view is None:
                return refused(
                    "ManagedSessionProtocolMismatch"
                    if observed.managedError is None
                    else observed.managedError.code
                )
            if (isinstance(value, AgentActionInput) and value.epoch != view.epoch) or (
                isinstance(value, AgentAnswerInput) and value.epoch != str(view.epoch)
            ):
                return refused("ReviewStale")
            if isinstance(value, AgentConversationInput) and not value.matches_session(
                view.target, view.epoch
            ):
                return refused("ReviewStale")
            if (
                isinstance(value, AgentSendInput)
                and value.composer_command == "goal"
                and "review-composer-goal/1" not in view.capabilities
            ):
                return refused("ReviewComposerGoalUnavailable")
            if (
                isinstance(value, AgentSendInput)
                and value.freshContext
                and FRESH_CONTEXT_CAPABILITY not in view.capabilities
            ):
                return refused("ReviewFreshContextUnavailable")
            if (
                isinstance(value, AgentSendInput)
                and value.compactBeforeSend
                and (
                    not view.resumeCompaction
                    or view.resumeCompaction.item != value.compactBeforeSend
                )
            ):
                return refused("ReviewCompactionUnavailable")
            if isinstance(value, AgentSendInput) and value.task_references:
                if (
                    view.target.foreground.provider != "Codex"
                    or TASK_REFERENCES_CAPABILITY not in view.capabilities
                ):
                    return refused("ReviewTaskReferencesUnavailable")
                if view.target.thread in value.task_references:
                    return refused("invalid_input")
            if isinstance(value, AgentSendInput) and value.thread_references:
                if (
                    view.environmentId is None
                    or THREAD_REFERENCES_CAPABILITY not in view.capabilities
                ):
                    return refused("ReviewThreadReferencesUnavailable")
            if isinstance(value, AgentActionInput):
                # The stored pre-handoff shape remains decodable for observation.
                # All new MCP completion writes require a private reference.
                if (
                    value.operation in MCP_CALLBACK_OPERATIONS
                    and value.callback_ref is None
                ):
                    return refused("mcp_callback_unavailable")
                if value.operation == SIDE_CHAT_OPERATION:
                    if (
                        view.environmentId is None
                        or SIDE_CHAT_CAPABILITY not in view.capabilities
                    ):
                        return refused("managed_action_unavailable")
                elif value.operation == "message.edit":
                    args = json.loads(value.body()).get("arguments", {})
                    turn, files = args.get("turnId"), args.get("restoreFiles")
                    if (
                        not value.targetId
                        or not isinstance(turn, str)
                        or type(files) is not bool
                    ):
                        return refused("invalid_input")
                    offer = await self.call(
                        [
                            "info",
                            target.handle,
                            "--machine",
                            target.machine,
                            "--conversation",
                            view.target.conversation.model_dump_json(),
                            "--epoch",
                            str(view.epoch),
                            "--turn",
                            turn,
                            "--item",
                            value.targetId,
                        ],
                        WirePromptOffer,
                    )
                    if isinstance(offer, WireFailure):
                        return refused(offer.code)
                    if (
                        offer.target != view.target
                        or offer.epoch != view.epoch
                        or offer.prompt.turn != turn
                        or offer.prompt.item != value.targetId
                    ):
                        return refused("ReviewStale")
                    if not offer.editFromHere or (
                        files and not offer.editFromHere.restoreFiles
                    ):
                        return refused("managed_action_unavailable")
                elif not any(
                    offer.operation == value.operation
                    and offer.target == value.targetId
                    and offer.reason is None
                    for offer in view.availableActions
                ):
                    return refused("managed_action_unavailable")
            if isinstance(value, AgentAnswerInput):
                answer = value.answer
                if value.is_message:
                    question = next(
                        (
                            q
                            for q in view.awaiting.messageQuestions
                            if q.id == value.handle
                        ),
                        None,
                    )
                    if question is None:
                        return refused("managed_question_unavailable")
                    if isinstance(answer, MessageReply) and (
                        len(answer.fields) != len(question.fields)
                        or any(
                            field.attachments and not offered.allowsAttachments
                            for field, offered in zip(
                                answer.fields, question.fields, strict=True
                            )
                        )
                    ):
                        return refused("managed_answer_unavailable")
                else:
                    request = next(
                        (r for r in view.awaiting.requests if r.handle == value.handle),
                        None,
                    )
                    if request is None:
                        return refused("managed_request_unavailable")
                    if isinstance(answer, OptionReply):
                        choices = (
                            request.approval.options
                            if isinstance(request, ApprovalRequest)
                            else request.question.exits
                        )
                        if not any(
                            o.id == answer.id and (not answer.note or o.note)
                            for o in choices
                        ):
                            return refused("managed_answer_unavailable")
                    elif (
                        not isinstance(answer, FieldsReply)
                        or not isinstance(request, QuestionRequest)
                        or not request.accepts(answer)
                    ):
                        return refused("managed_answer_unavailable")
        lifecycle = None
        if view is not None and tool_id in {"agent.send", "agent.answer", "agent.stop"}:
            if view.savedRef is None:
                return refused("saved_authority_unavailable")
            if (
                isinstance(value, AgentStopInput)
                and value.scope
                and value.scope.startswith("turn/")
                and value.scope != view.runningTurnRef
            ):
                return refused("scope_changed")
            placement = await self.resolve_machine(
                target.machine, profile=view.target.profile, interface="managed"
            )
            if isinstance(placement, AgentError):
                return placement
            lifecycle = placement.lifecycle
            selected = observed.session.liveTargets[0].address
            if lifecycle is None or (lifecycle.host, lifecycle.enrollment) != (
                selected.host,
                selected.enrollment,
            ):
                return refused("saved_authority_unavailable")
        managed_live = [
            t.ref()
            for t in observed.session.liveTargets
            if t.binding.kind == "managed"
            and view is not None
            and t.address.host == view.target.session.machine
            and t.binding.value.conversation == view.target.session.conversationId
            and t.binding.value.epoch == str(view.epoch)
        ]
        if tool_id == "agent.close" and observed.session.closeRef is None:
            return refused("current_close_reference_unavailable")
        return AgentWriteTarget(
            close_ref=observed.session.closeRef if tool_id == "agent.close" else None,
            live=managed_live[0] if len(managed_live) == 1 else None,
            lifecycle=lifecycle,
            target=target,
            ref=observed.session.ref,
            name=observed.session.name,
            profile=None
            if observed.session.agent is None
            else observed.session.agent.profile,
            managed=True if managed else None,
            managed_epoch=None if view is None else view.epoch,
            managed_actor=None if view is None else view.target,
            managed_environment_id=None if view is None else view.environmentId,
        )

    async def resolve_machine(
        self,
        machine: AgentLabel,
        profile: str | None = None,
        *,
        interface: str | None = None,
        fresh_assignment: AgentDelegateInput | None = None,
    ) -> AgentPlacement | AgentError:
        """Bind the enrolled execution host and the authority for this operation."""
        roster = await self.call(["status"], WireFleetStatus, inventory=True)
        if isinstance(roster, WireFailure):
            return AgentError(code="roster_unavailable", dispatch="not_sent")
        try:
            matches = [
                placement
                for placement in roster.enrolled()
                if placement.machine == machine
            ]
        except ValueError:
            return AgentError(code="roster_unavailable", dispatch="not_sent")
        if len(matches) == 1:
            if profile is None:
                return matches[0]
            if interface not in {"native", "managed"}:
                return AgentError(
                    code="launch_interface_required",
                    dispatch="not_sent",
                    machine=machine,
                )
            listed = await self.call(
                ["list", "--machine", machine], WireInventory, inventory=True
            )
            peers = (
                ()
                if isinstance(listed, WireFailure)
                else tuple(
                    p for p in listed.peers if p.machine == matches[0].machine_id
                )
            )
            if len(peers) != 1 or peers[0].profiles is None:
                return AgentError(
                    code="machine_unavailable", dispatch="not_sent", machine=machine
                )
            advertised = peers[0].lifecycleAuthority
            authority = advertised.identity() if advertised is not None else None
            if authority is None:
                return AgentError(
                    code="host_scope_unavailable", dispatch="not_sent", machine=machine
                )
            profiles = [p for p in peers[0].profiles if p.key == profile]
            if len(profiles) == 1:
                selected = profiles[0]
                if interface in selected.usable_interfaces and (
                    interface == "managed" or fresh_assignment is None
                ):
                    return AgentPlacement(
                        machine=machine, machine_id=authority.host, lifecycle=authority
                    )
                if (
                    fresh_assignment is not None
                    and interface == "native"
                    and "native" in selected.usable_interfaces
                    and selected.provider == "Antigravity"
                ):
                    grant = self.native_research_grant
                    if (
                        not selected.nativeAssignment
                        or grant is None
                        or (
                            grant.machine_id,
                            grant.profile,
                            grant.account,
                            grant.cwd,
                        )
                        != (
                            matches[0].machine_id,
                            selected.key,
                            selected.accountScope,
                            fresh_assignment.cwd,
                        )
                    ):
                        return AgentError(
                            code="native_research_not_enrolled",
                            dispatch="not_sent",
                            machine=machine,
                        )
                    brief = fresh_assignment.brief
                    if brief.startswith(("/", "!")):
                        refusal = "terminal_command_unsupported"
                    elif brief != brief.strip() or any(
                        c != "\n" and unicodedata.category(c) == "Cc" for c in brief
                    ):
                        refusal = "terminal_text_unsupported"
                    elif (
                        fresh_assignment.mode != "direct"
                        or not brief
                        or fresh_assignment.scratch
                        or fresh_assignment.after
                        or fresh_assignment.target
                        or fresh_assignment.thread_references
                    ):
                        refusal = "native_assignment_unsupported"
                    else:
                        return AgentPlacement(
                            machine=machine,
                            machine_id=grant.machine_id,
                            native_research=grant,
                            lifecycle=authority,
                        )
                    return AgentError(
                        code=refusal, dispatch="not_sent", machine=machine
                    )
                if reason := selected.unavailable.get(interface):
                    return AgentError(code=reason, dispatch="not_sent", machine=machine)
            return AgentError(
                code="interface_unavailable" if profiles else "profile_unknown",
                dispatch="not_sent",
                machine=machine,
            )
        return AgentError(
            code="machine_ambiguous" if matches else "machine_unknown",
            dispatch="not_sent",
            machine=machine,
        )

    async def _target(
        self, value: AgentTargetInput, context: ExecutionContext
    ) -> AgentWriteTarget:
        stored = await self._actions.get(self._effect_id(context))
        if stored is None or stored.agent_target is None:
            raise RuntimeError("addressed action lacks captured target")
        captured = stored.agent_target
        if captured.target != value.target:
            raise RuntimeError("action substituted model target")
        return captured

    @staticmethod
    def _failure(
        value: WireFailure,
        *,
        target: AgentTarget | None = None,
    ) -> Never:
        raise DeclaredToolFailure(
            AgentError(code=value.code, dispatch=value.dispatch, target=target),
            actual_attempts=1,
        )

    async def _receipt[R: BaseModel](
        self,
        operation: str,
        value: AgentReceiptInput,
        observed: AgentObservation,
        context: ExecutionContext,
        model: type[R],
        *,
        capture: AgentWriteTarget | None = None,
        placement: AgentPlacement | None = None,
        launch_id: UUID | None = None,
        expected_account: str | None = None,
    ) -> HandlerSuccess[R]:
        try:
            projected = classify_agent_receipt(
                operation,
                value,
                observed,
                capture=capture,
                placement=placement,
                action_id=self._effect_id(context),
                launch_id=launch_id,
                expected_account=expected_account,
            )
        except ValueError as exc:
            raise AgentOutcomeUnknown("invalid write receipt; not replayed") from exc
        await self._stage(context, observed)
        if not settled_agent_receipt(projected):
            raise AgentOutcomeUnknown(
                "write outcome unknown; captured evidence retained"
            )
        if isinstance(projected, AgentError):
            raise DeclaredToolFailure(projected, actual_attempts=1)
        assert isinstance(projected, model)
        return HandlerSuccess(projected, actual_attempts=1)

    async def list(
        self, value: AgentListInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentListResult]:
        argv = ["list"]
        if value.machine is not None:
            argv += ["--machine", value.machine]
        if value.group is not None:
            argv += ["--group", value.group]
        if value.unassigned:
            argv += ["--unassigned"]
        result = await self.call(argv, WireInventory, inventory=True)
        if isinstance(result, WireFailure):
            self._failure(result)
        research = self.native_research_grant
        peers = tuple(
            AgentPeerResult(
                machine=p.label,
                terminal_unavailable=p.terminalUnavailable,
                ok=p.ok,
                observedAt=p.observedAt,
                profiles=tuple(
                    AgentProfileResult(
                        key=x.key,
                        label=x.label,
                        provider=x.provider,
                        native_research_cwd=research.cwd
                        if (
                            research is not None
                            and x.nativeAssignment
                            and "native" in x.usable_interfaces
                            and x.provider == "Antigravity"
                            and (p.machine, x.key, x.accountScope)
                            == (research.machine_id, research.profile, research.account)
                        )
                        else None,
                        interfaces=x.usable_interfaces,
                        unavailable=AgentProfileUnavailable(
                            native=x.unavailable.get("native"),
                            managed=x.unavailable.get("managed"),
                        ),
                    )
                    for x in p.profiles or ()
                ),
                sessions=tuple(_session(p.label, s) for s in p.sessions or ()),
                error=None if p.error is None else p.error.code,
            )
            for p in result.peers
        )
        return HandlerSuccess(
            AgentListResult(partial=result.partial, peers=peers), actual_attempts=1
        )

    async def info(
        self, value: AgentInfoInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentInfoResult]:
        target = value.target
        command = ["info", target.handle, "--machine", target.machine]
        if value.usageLimits:
            command.append("--usage-limits")
        result = await self.call(command, ObservedSession)
        if isinstance(result, WireFailure):
            self._failure(result, target=target)
        row = _session(result.label, result.session)
        if row.target != target:
            raise ValueError("inspection substituted target")
        view = result.managed
        if value.usageLimits and (view is None or view.usageLimits is None):
            self._failure(
                WireFailure(code="ReviewSourceOffline", dispatch="not_sent"),
                target=target,
            )
        if view is not None and not result.matches_managed_actor():
            raise ValueError("managed inspection substituted actor")
        if (
            view is not None
            and view.usageLimits is not None
            and (
                view.usageLimits.key != view.target.profile
                or view.usageLimits.provider != view.target.foreground.provider
            )
        ):
            raise ValueError("allowance inspection substituted provider account")
        managed = None
        if view is not None:
            public = view.model_dump(
                exclude={"target", "availableActions"}, exclude_unset=True
            )
            offers = self.mcp_callbacks.offers(
                view.target, view.epoch, view.availableActions
            )
            if "availableActions" in view.model_fields_set:
                public["availableActions"] = offers
            managed = AgentManagedView.model_validate(public)
        projected = AgentInfoResult(
            target=target,
            terminal=row,
            conversation=None if view is None else view.target.conversation,
            managed=managed,
            managedError=None
            if result.managedError is None
            else result.managedError.code,
        )
        return HandlerSuccess(projected, actual_attempts=1)

    async def work_inspect(
        self, value: AgentWorkInspectInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentWorkInspectResult]:
        target = value.target
        result = await self.call(
            [
                "info",
                target.handle,
                "--machine",
                target.machine,
                "--work-id",
                value.workId,
                "--conversation",
                value.conversation.model_dump_json(),
                "--epoch",
                str(value.epoch),
            ],
            WireWorkInspectionPage,
        )
        if isinstance(result, WireFailure):
            self._failure(result, target=target)
        inspection = result.workInspection
        if (
            result.session.handle() != target.handle
            or result.conversation != value.conversation
            or result.epoch != value.epoch
            or result.workId != value.workId
            or (inspection is not None and inspection.id != value.workId)
        ):
            self._failure(
                WireFailure(code="ReviewStale", dispatch="not_sent"), target=target
            )
        if (inspection is None) == (result.queuedMessage is None):
            self._failure(
                WireFailure(code="ReviewWorkScopeUnavailable", dispatch="not_sent"),
                target=target,
            )
        return HandlerSuccess(
            AgentWorkInspectResult(
                target=target,
                conversation=result.conversation,
                epoch=result.epoch,
                workInspection=inspection,
                queuedMessage=result.queuedMessage,
            ),
            actual_attempts=1,
        )

    async def feedback(
        self, value: AgentFeedbackInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentFeedbackResult]:
        captured = await self._target(value, context)
        argv = [
            "feedback",
            "--ref",
            captured.ref,
            "--conversation",
            value.conversation.model_dump_json(),
            "--epoch",
            str(value.epoch),
            "--output",
            value.output,
        ]
        if value.report is not None:
            argv.append("--stdin")
        if value.includeProviderLogs:
            argv.append("--include-provider-logs")
        observed = await self.call(
            argv,
            WireFeedbackResult,
            text=value.report,
            write=True,
            deadline_seconds=AGENT_FEEDBACK_SECONDS,
        )
        return await self._receipt(
            "feedback", value, observed, context, AgentFeedbackResult, capture=captured
        )

    async def read(
        self, value: AgentReadInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentReadView]:
        if value.saved is not None:
            args = ["read", value.saved, "--view", value.view]
            if value.cursor is not None:
                args.extend(["--cursor", value.cursor])
            page = await self.call(args, WireOrchestrationPage)
            if isinstance(page, WireFailure):
                self._failure(page)
            return HandlerSuccess(AgentReadView(page=page), actual_attempts=1)
        target = value.terminal
        assert target is not None
        result = await self.call(
            [
                "terminal",
                "read",
                target.handle,
                "--machine",
                target.machine,
                "--max-bytes",
                str(value.maxBytes or 16384),
            ],
            WireReadResult,
        )
        if isinstance(result, WireFailure):
            self._failure(result, target=target)
        return HandlerSuccess(
            AgentReadView(terminal=_output(target, result)), actual_attempts=1
        )

    async def wait(
        self, value: AgentWaitInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentWaitResult]:
        event = await self.wait_for_managed_work(
            ManagedSubject.parse(value.subject),
            value.timeoutSeconds,
            deadline_seconds=value.timeoutSeconds + AGENT_CALL_SECONDS,
        )
        if isinstance(event, WireFailure):
            self._failure(event)
        return HandlerSuccess(event.summary(), actual_attempts=1)

    async def wait_for_managed_work(
        self, subject: ManagedSubject, timeout_seconds: int, *, deadline_seconds: float
    ) -> WireOrchestrationWait | WireFailure:
        event = await self.call(
            ["wait", subject.ref(), "--timeout", f"{timeout_seconds}s"],
            WireOrchestrationWait,
            deadline_seconds=deadline_seconds,
        )
        if isinstance(event, WireOrchestrationWait) and event.root.subject != subject:
            raise ValueError("wait returned another subject")
        return event

    async def input_history(
        self, value: AgentInputHistoryInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentInputHistoryResult]:
        target = value.target
        argv = ["input-history", target.handle, "--machine", target.machine, "--stdin"]
        if value.scope is not None:
            argv.extend(["--history-scope", value.scope])
        result = await self.call(argv, WireInputHistory, text=value.query)
        if isinstance(result, WireFailure):
            self._failure(result, target=target)
        return HandlerSuccess(
            AgentInputHistoryResult(
                target=target,
                conversation=result.conversation,
                epoch=result.epoch,
                editor=result.editor,
                entries=result.entries,
                more=result.more,
            ),
            actual_attempts=1,
        )

    async def draft_edit(
        self, value: AgentDraftEditInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentDraftEditResult]:
        captured = await self._target(value, context)
        action_id = self._effect_id(context)
        try:
            response = await self.call(
                [
                    "draft-edit",
                    "--ref",
                    captured.ref,
                    "--id",
                    str(action_id),
                    "--stdin",
                ],
                WireDraftEditResult,
                text=value.model_dump_json(exclude={"target"}, exclude_none=True),
                write=True,
            )
        except AgentOutcomeUnknown:
            response = WireFailure(
                code="unavailable", dispatch="unknown", actionId=action_id
            )
        observed: WireFailure | AgentDraftEditResult
        if isinstance(response, WireFailure):
            observed = response
        else:
            if (
                value.start is None
                and response.state == "applied"
                and response.editor.revision == response.appliedRevision
            ):
                expected = ({"text": value.text},) if value.text else ()
                if response.editor.segments != expected:
                    raise AgentOutcomeUnknown("receipt contains different draft text")
            observed = AgentDraftEditResult(
                actionId=action_id,
                target=value.target,
                state=response.state,
                editor=response.editor.stamp(),
                caret=response.caret,
                appliedRevision=response.appliedRevision,
            )
        return await self._receipt(
            "draft_edit",
            value,
            observed,
            context,
            AgentDraftEditResult,
            capture=captured,
        )

    async def conversations(
        self, value: AgentConversationsInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentConversationsResult]:
        target = value.target
        argv = ["conversations", target.handle, "--machine", target.machine]
        if value.query:
            argv.append(f"--query={value.query}")
        result = await self.call(argv, WireConversationSearch)
        if isinstance(result, WireFailure):
            self._failure(result, target=target)
        return HandlerSuccess(
            AgentConversationsResult.model_validate(
                {"target": target, **result.root.model_dump()}
            ),
            actual_attempts=1,
        )

    async def worktrees(
        self, value: AgentTargetInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentWorktreesResult]:
        target = value.target
        result = await self.call(
            ["worktrees", target.handle, "--machine", target.machine],
            WireWorktrees,
        )
        if isinstance(result, WireFailure):
            self._failure(result, target=target)
        return HandlerSuccess(
            AgentWorktreesResult(target=target, **result.model_dump(exclude_none=True)),
            actual_attempts=1,
        )

    async def saved_conversations(
        self, value: SavedConversationsInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[SavedConversationsPage]:
        args = [
            "saved-conversations",
            "--machine-id",
            value.machineId,
            "--profile",
            value.profile,
        ]
        if value.cwd:
            args.extend(["--cwd", value.cwd])
        if value.query:
            args.append(f"--query={value.query}")
        if move := value.move:
            args.extend(
                [
                    "--move",
                    move.thread,
                    "--neighbor",
                    move.neighbor,
                    "--visible",
                    ",".join(move.visible),
                ]
            )
        page = await self.call(args, SavedConversationsPage)
        if isinstance(page, WireFailure):
            self._failure(page)
        return HandlerSuccess(page, actual_attempts=1)

    async def lifecycle_status(
        self, value: SavedConversationAddress, context: ExecutionContext | None = None
    ) -> HandlerSuccess[ConversationLifecycle]:
        state = await self.call(value.lifecycle_args(), ConversationLifecycle)
        if isinstance(state, WireFailure):
            self._failure(state)
        return HandlerSuccess(state, actual_attempts=1)

    async def lifecycle(
        self, value: AgentLifecycleInput | AgentTriageInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentLifecycleReceipt]:
        action_id = self._effect_id(context)
        argv = [*value.lifecycle_args(), "--id", str(action_id)]
        try:
            observed = await self.call(
                [*argv, *value.change_args()],
                AgentLifecycleReceipt,
                write=True,
            )
        except AgentOutcomeUnknown:
            observed = WireFailure(code="unavailable", dispatch="unknown")
        if isinstance(observed, WireFailure) and observed.dispatch == "unknown":
            recovered = await self.call([*argv, "--observe"], AgentLifecycleReceipt)
            if isinstance(recovered, AgentLifecycleReceipt):
                observed = recovered
        return await self._receipt(
            "triage" if isinstance(value, AgentTriageInput) else "lifecycle",
            value,
            observed,
            context,
            AgentLifecycleReceipt,
        )

    async def lifecycle_observe(
        self, value: AgentObserveInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentLifecycleReceipt]:
        stored = await self._actions.get(
            value.actionId, source_conversation_id=self.source_conversation_id
        )
        if (
            stored is None
            or stored.tool_name not in {"agent.lifecycle", "agent.triage"}
            or not stored.attempts
        ):
            self._failure(WireFailure(code="action_not_found", dispatch="not_sent"))
        model = (
            AgentTriageInput
            if stored.tool_name == "agent.triage"
            else AgentLifecycleInput
        )
        original = model.model_validate(stored.payload)
        receipt = await self.call(
            [*original.lifecycle_args(), "--id", str(value.actionId), "--observe"],
            AgentLifecycleReceipt,
        )
        if isinstance(receipt, WireFailure):
            self._failure(receipt)
        if not receipt.matches(original, value.actionId):
            self._failure(WireFailure(code="invalid_response", dispatch="not_sent"))
        return HandlerSuccess(receipt, actual_attempts=1)

    async def worktree_remove(
        self, value: AgentWorktreeRemoveInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentWorktreeRemovalReceipt]:
        action_id = self._effect_id(context)
        stored = await self._actions.get(action_id)
        if stored is None or stored.agent_placement != AgentPlacement(
            machine=value.machine, machine_id=value.machineId
        ):
            raise RuntimeError("worktree removal lacks its captured machine")
        if (prior_id := value.selection.confirmHoldersOf) is not None:
            prior = await self._actions.get(
                UUID(prior_id), source_conversation_id=self.source_conversation_id
            )
            invalid = WireFailure(
                code="holder_confirmation_invalid", dispatch="not_sent"
            )
            if (
                prior is None
                or prior.tool_name != "agent.worktree_remove"
                or not prior.attempts
                or prior.origin_message_id == stored.origin_message_id
                or prior.agent_placement != stored.agent_placement
            ):
                self._failure(invalid)
            original = AgentWorktreeRemoveInput.model_validate(prior.payload).selection
            if original.model_copy(
                update={"confirmHoldersOf": None}
            ) != value.selection.model_copy(update={"confirmHoldersOf": None}):
                self._failure(invalid)
        try:
            observed = await self.call(
                [
                    "worktree-remove",
                    "--machine-id",
                    value.machineId,
                    "--id",
                    str(action_id),
                    "--stdin",
                ],
                AgentWorktreeRemovalReceipt,
                text=value.selection.model_dump_json(exclude_none=True),
                write=True,
                deadline_seconds=35,
            )
        except AgentOutcomeUnknown:
            observed = WireFailure(code="unavailable", dispatch="unknown")
        return await self._receipt(
            "worktree_remove", value, observed, context, AgentWorktreeRemovalReceipt
        )

    async def worktree_removal(
        self, value: AgentWorktreeRemovalInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentWorktreeRemovalReceipt]:
        stored = await self._actions.get(
            value.actionId, source_conversation_id=self.source_conversation_id
        )
        if (
            stored is None
            or stored.tool_name != "agent.worktree_remove"
            or not stored.attempts
        ):
            self._failure(WireFailure(code="action_not_found", dispatch="not_sent"))
        argv = [
            "worktree-remove",
            "--machine-id",
            stored.agent_placement.machine_id,
            "--id",
            str(value.actionId),
            "--observe",
        ]
        if value.waitSeconds:
            argv += ["--timeout", f"{value.waitSeconds}s"]
        observed = await self.call(argv, AgentWorktreeRemovalReceipt)
        if isinstance(observed, WireFailure):
            self._failure(observed)
        if observed.actionId != value.actionId:
            self._failure(WireFailure(code="invalid_response", dispatch="not_sent"))
        return HandlerSuccess(observed, actual_attempts=1)

    async def workspace_reference(
        self,
        value: AgentWorkspaceReferenceInput,
        context: ExecutionContext | None = None,
    ) -> HandlerSuccess[AgentWorkspaceReferenceResult]:
        target = value.target
        result = await self.call(
            [
                "workspace-reference",
                target.handle,
                "--machine",
                target.machine,
                "--stdin",
            ],
            WireWorkspaceReference,
            text=value.model_dump_json(exclude={"target"}, exclude_none=True),
        )
        if isinstance(result, WireFailure):
            self._failure(result, target=target)
        if not result.matches(value):
            self._failure(
                WireFailure(code="protocol_error", dispatch="not_sent"), target=target
            )
        return HandlerSuccess(
            AgentWorkspaceReferenceResult(target=target, **result.model_dump()),
            actual_attempts=1,
        )

    async def start(
        self, value: AgentStartInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentStartResult]:
        stored = await self._actions.get(self._effect_id(context))
        if stored is None or stored.agent_placement.machine != value.machine:
            raise RuntimeError("start lacks its captured machine")
        machine_id = stored.agent_placement.machine_id
        argv = [
            "start",
            *([] if value.name is None else [value.name]),
            "--machine-id",
            machine_id,
            "--interface",
            value.interface or "managed",
            "--profile",
            value.profile,
        ]
        if value.scratch:
            argv.append("--scratch")
        for flag, item in (
            ("cwd", value.cwd),
            ("group", value.group),
            ("model", value.model),
            ("effort", value.effort),
        ):
            if item is not None:
                argv += ["--" + flag, item]
        result: WireStartResult | WireFailure
        launch_id = self._effect_id(context)
        expected_account = None
        if value.trustActionId is not None:
            grant = await self._actions.get(
                value.trustActionId, source_conversation_id=self.source_conversation_id
            )
            consent = (
                await self._trust_observation(grant)
                if grant is not None
                and grant.tool_name == "agent.trust_grant"
                and grant.attempts
                and grant.agent_placement == stored.agent_placement
                else None
            )
            if (
                consent is None
                or consent.state != "applied"
                or consent.target.profile != value.profile
                or (value.cwd is not None and value.cwd != consent.target.cwd)
            ):
                refusal = WireFailure(
                    code="workspace_consent_unconfirmed", dispatch="not_sent"
                )
                await self._stage(context, refusal)
                self._failure(refusal)
            if value.cwd is None:
                argv += ["--cwd", consent.target.cwd]
            expected_account = consent.target.account
            argv += ["--expected-account", expected_account]
            if consent.target.scope == "session":
                launch_id = consent.decisionId
        scoped_launch = stored.agent_placement.observe_operation(launch_id)
        if (value.interface or "managed") == "managed":
            if stored.agent_placement.lifecycle is None:
                self._failure(
                    WireFailure(
                        code="original_launch_scope_unavailable", dispatch="not_sent"
                    )
                )
            try:
                born = await self.call(
                    [*argv, "--id", scoped_launch], WireOrchestrationStart, write=True
                )
            except AgentOutcomeUnknown:
                born = await self.call(
                    [
                        "start",
                        "--machine-id",
                        machine_id,
                        "--id",
                        scoped_launch,
                        "--observe",
                    ],
                    WireOrchestrationStart,
                )
                if isinstance(born, WireFailure):
                    born = WireFailure(
                        code=born.code, dispatch="unknown", ref=scoped_launch
                    )
            return await self._receipt(
                "start",
                value,
                born,
                context,
                AgentStartResult,
                placement=stored.agent_placement,
                launch_id=launch_id,
                expected_account=expected_account,
            )
        if stored.agent_placement.lifecycle is None:
            observed = WireFailure(
                code="original_launch_scope_unavailable", dispatch="unknown"
            )
        else:
            try:
                observed = await self.call(
                    [*argv, "--id", scoped_launch], WireManagedLaunch, write=True
                )
            except AgentOutcomeUnknown:
                observed = WireFailure(code="unavailable", dispatch="unknown")
        if (isinstance(observed, WireFailure) and observed.dispatch == "unknown") or (
            isinstance(observed, WireManagedLaunch)
            and observed.state in {"claimed", "unknown"}
        ):
            recovered = await self.call(
                [
                    "start",
                    "--machine-id",
                    machine_id,
                    "--id",
                    scoped_launch,
                    "--observe",
                ],
                WireManagedLaunch,
            )
            if isinstance(recovered, WireManagedLaunch) and recovered.matches_launch(
                scoped_launch, stored.agent_placement, expected_account
            ):
                observed = recovered
        if isinstance(observed, WireFailure):
            result = observed
        elif not observed.matches_launch(
            scoped_launch, stored.agent_placement, expected_account
        ) or observed.interface != (value.interface or "managed"):
            raise AgentOutcomeUnknown(
                "launch receipt changed its action id or destination"
            )
        else:
            projection: dict[str, object] = {
                "label": value.machine,
                "machine": machine_id,
                "creation": "unknown",
                "prompt": "not_requested",
            }
            if observed.ref is not None and observed.handle is not None:
                projection.update(
                    creation="created",
                    target=observed.ref,
                    handle=observed.terminal_handle(),
                )
            elif observed.state == "refused":
                projection.update(
                    creation="not_sent",
                    failure=WireFailure(code="launch_refused", dispatch="not_sent"),
                )
                if observed.attention is not None:
                    projection["attention"] = observed.attention
            result = WireStartResult.model_validate(projection)
        return await self._receipt(
            "start",
            value,
            result,
            context,
            AgentStartResult,
            placement=stored.agent_placement,
        )

    async def refresh_launch_scope(
        self, placement: AgentPlacement
    ) -> AgentPlacement | AgentError:
        authority = await self.call(
            ["capabilities", "--machine-id", placement.machine_id],
            WireLifecycleAuthority,
        )
        if isinstance(authority, WireFailure):
            return AgentError(code=authority.code, dispatch="not_sent")
        if (
            authority.host != placement.machine_id
            or placement.lifecycle is None
            or authority.enrollment != placement.lifecycle.enrollment
        ):
            return AgentError(code="host_scope_unavailable", dispatch="not_sent")
        return placement.model_copy(update={"lifecycle": authority.identity()})

    async def trust_inspect(
        self, value: AgentTrustInspectInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentTrustInspection]:
        placement = await self.resolve_machine(value.machine)
        if isinstance(placement, AgentError):
            raise DeclaredToolFailure(placement, actual_attempts=1)
        launch_id = value.launchId or uuid4()
        result = await self.call(
            [
                "workspace-trust",
                "inspect",
                "--machine-id",
                placement.machine_id,
                "--profile",
                value.profile,
                *(["--cwd", value.cwd] if value.cwd is not None else ["--scratch"]),
                "--launch-id",
                str(launch_id),
            ],
            WireTrustInspection,
        )
        if isinstance(result, WireFailure):
            self._failure(result)
        if result.profile != value.profile or (
            result.scope == "session" and result.launchId != launch_id
        ):
            self._failure(WireFailure(code="protocol_error", dispatch="not_sent"))
        return HandlerSuccess(
            AgentTrustInspection(
                machine=value.machine,
                machineId=placement.machine_id,
                target=result.target(),
                state=result.state,
                trustedBy=result.trustedBy,
            ),
            actual_attempts=1,
        )

    async def trust_grant(
        self, value: AgentTrustGrantInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentTrustResult]:
        action_id = self._effect_id(context)
        stored = await self._actions.get(action_id)
        if stored is None or stored.agent_placement != AgentPlacement(
            machine=value.machine, machine_id=value.machineId
        ):
            raise RuntimeError("workspace grant lacks its captured machine")
        try:
            observed = await self.call(
                [
                    "workspace-trust",
                    "grant",
                    "--machine-id",
                    stored.agent_placement.machine_id,
                    "--id",
                    str(value.decision_id(action_id)),
                    "--stdin",
                ],
                WireTrustReceipt,
                text=value.target.model_dump_json(exclude_none=True),
                write=True,
                deadline_seconds=40,
            )
        except AgentOutcomeUnknown:
            observed = WireFailure(code="unavailable", dispatch="unknown")
        if isinstance(observed, WireFailure) and observed.actionId in {
            None,
            value.decision_id(action_id),
        }:
            observed = observed.model_copy(update={"actionId": action_id})
        return await self._receipt(
            "trust_grant", value, observed, context, AgentTrustResult
        )

    async def _trust_observation(self, stored: StoredAction) -> AgentTrustResult:
        original = AgentTrustGrantInput.model_validate(stored.payload)
        decision_id = original.decision_id(stored.id)
        observed = await self.call(
            [
                "workspace-trust",
                "observe",
                "--machine-id",
                stored.agent_placement.machine_id,
                "--id",
                str(decision_id),
            ],
            WireTrustReceipt,
        )
        if isinstance(observed, WireTrustReceipt) and observed.matches(
            original, stored.id
        ):
            return AgentTrustResult(
                actionId=stored.id,
                decisionId=decision_id,
                machine=original.machine,
                machineId=original.machineId,
                target=original.target,
                state=observed.state,
                reason=observed.reason,
                trustedBy=observed.trustedBy,
            )
        reason = (
            observed.code
            if isinstance(observed, WireFailure)
            else "workspace_receipt_mismatch"
        )
        state = "unknown"
        if (
            isinstance(observed, WireFailure)
            and stored.status == "failed"
            and stored.result is not None
            and (control := stored.result.get("control")) is not None
        ):
            evidence = validate_stored_agent_evidence("trust_grant", control)
            if (
                isinstance(failure := evidence.observed, WireFailure)
                and failure.dispatch == "not_sent"
            ):
                state, reason = "not_sent", failure.code
        return AgentTrustResult(
            actionId=stored.id,
            decisionId=decision_id,
            machine=original.machine,
            machineId=original.machineId,
            target=original.target,
            state=state,
            reason=reason,
        )

    async def trust_observe(
        self, value: AgentObserveInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentTrustResult]:
        stored = await self._actions.get(
            value.actionId, source_conversation_id=self.source_conversation_id
        )
        if (
            stored is None
            or stored.tool_name != "agent.trust_grant"
            or not stored.attempts
        ):
            self._failure(WireFailure(code="action_not_found", dispatch="not_sent"))
        return HandlerSuccess(await self._trust_observation(stored), actual_attempts=1)

    async def _write(
        self,
        operation: str,
        value: AgentTargetInput,
        context: ExecutionContext,
        *,
        text: str | None = None,
        keys: tuple[str, ...] = (),
    ) -> HandlerSuccess[AgentControlResult]:
        captured = await self._target(value, context)
        argv = ["terminal", operation, "--ref", captured.ref]
        if text is not None:
            argv += ["--stdin"]
        argv += list(keys)
        result = await self.call(argv, AgentWriteResult, text=text, write=True)
        return await self._receipt(
            operation, value, result, context, AgentControlResult
        )

    async def native_assignment_body(
        self, request: AgentDelegateInput, grant: NativeResearchGrant
    ) -> str | WireFailure:
        """Resolve only the conversation uploads explicitly selected in the action."""
        from jarvis.attachments import CustodyConflict

        files: list[dict[str, str]] = []
        names: set[str] = set()
        remaining = NATIVE_ASSIGNMENT_INPUT_BYTES
        try:
            for identifier in request.attachments:
                original = await self._attachments.inspect(identifier)
                if (
                    original is None
                    or original.size_bytes is None
                    or not original.sha256
                ):
                    return WireFailure(
                        code="attachment_unavailable", dispatch="not_sent"
                    )
                if original.size_bytes > remaining:
                    return WireFailure(code="input_limit", dispatch="not_sent")
                name = original.filename or "attachment"
                if (
                    name in names
                    or name.startswith(".")
                    or "/" in name
                    or "\\" in name
                    or len(name.encode()) > 255
                    or any(unicodedata.category(c) == "Cc" for c in name)
                ):
                    return WireFailure(
                        code="native_source_name_unavailable", dispatch="not_sent"
                    )
                record, source = await self._attachments.open_pending(identifier)
                with source:
                    data = source.read(original.size_bytes + 1)
                digest = hashlib.sha256(data).hexdigest()
                if (len(data), digest, record.sha256) != (
                    original.size_bytes,
                    original.sha256,
                    original.sha256,
                ):
                    return WireFailure(
                        code="attachment_unavailable", dispatch="not_sent"
                    )
                names.add(name)
                remaining -= len(data)
                files.append(
                    {
                        "name": name,
                        "sha256": digest,
                        "contentsBase64": base64.b64encode(data).decode("ascii"),
                    }
                )
        except (CustodyConflict, OSError, WorkspaceError):
            return WireFailure(code="attachment_unavailable", dispatch="not_sent")
        body = json.dumps(
            {
                "brief": request.brief,
                "grant": {"permission": "Supervised", "interaction": "default"},
                "ownConversationTaskControl": grant.own_conversation_task_control,
                "files": files,
                "billing": "included",
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if len(body.encode("utf-8")) > NATIVE_ASSIGNMENT_INPUT_BYTES:
            return WireFailure(code="input_limit", dispatch="not_sent")
        return body

    async def call_with_files[T: BaseModel](
        self,
        argv: list[str],
        model: type[T],
        text: str,
        attachments: tuple[int | UUID, ...],
    ) -> T | WireFailure:
        from jarvis.attachments import CustodyConflict

        if not attachments:
            return await self.call(argv, model, text=text, write=True)
        async with AsyncExitStack() as opened:
            uploads = tuple(part for part in attachments if isinstance(part, UUID))
            files: list[Path] = []
            if uploads:
                try:
                    files = await opened.enter_async_context(
                        self._attachments.selected_files(uploads)
                    )
                except (CustodyConflict, OSError, WorkspaceError):
                    return WireFailure(
                        code="attachment_unavailable", dispatch="not_sent"
                    )
            argv = list(argv)
            paths = iter(files)
            for part in attachments:
                if isinstance(part, int):
                    argv.extend(("--queue-part", str(part)))
                else:
                    argv.extend(("--attach", str(next(paths))))
            return await self.call(
                argv,
                model,
                text=text,
                write=True,
                deadline_seconds=AGENT_UPLOAD_SECONDS,
            )

    async def submit_managed_input(
        self,
        subject: ManagedSubject,
        text: str,
        attachments: tuple[UUID, ...],
        references: tuple[AgentThreadReference, ...],
    ) -> WireOrchestrationReceipt | WireFailure:
        key = subject.root.key.key()
        argv = ["send", subject.address.ref(), "--id", key, "--stdin"]
        for reference in references:
            argv.extend(["--thread-reference", reference.model_dump_json()])
        return await self.call_with_files(
            argv, WireOrchestrationReceipt, text, attachments
        )

    async def _managed_call(
        self,
        value: AgentSendInput | AgentActionInput | AgentAnswerInput,
        captured: AgentWriteTarget,
        action_id: UUID,
        *,
        observe: bool,
    ) -> (
        WireManagedReceipt
        | WireOrchestrationReceipt
        | WireAnswerReceipt
        | WireMessageAnswerReceipt
        | WireSideChatReceipt
        | WireFailure
    ):
        actor, epoch = captured.managed_actor, captured.managed_epoch
        if actor is None or epoch is None:
            raise RuntimeError("managed operation lacks its exact actor")
        address = [
            "--ref",
            captured.ref,
            "--epoch",
            str(epoch),
            "--conversation",
            actor.conversation.model_dump_json(),
        ]
        if isinstance(value, AgentAnswerInput):
            subject = captured.input_subject(action_id)
            if subject is None:
                return WireFailure(
                    code="saved_authority_unavailable", dispatch="not_sent"
                )
            ref = value.ref(subject.address.ref())
            answer = value.answer
            argv = ["answer", ref, "--id", subject.root.key.key()]
            if observe:
                receipt = await self.call(
                    [*argv, "--observe"],
                    WireMessageAnswerReceipt if value.is_message else WireAnswerReceipt,
                )
            elif isinstance(answer, OptionReply):
                receipt = await self.call(
                    [
                        *argv,
                        "--option",
                        answer.id,
                        *(["--note", answer.note] if answer.note else []),
                    ],
                    WireAnswerReceipt,
                    write=True,
                )
            elif isinstance(answer, FieldsReply):
                files = answer.files()
                response = answer.body()
                async with AsyncExitStack() as opened:
                    if files:
                        from jarvis.attachments import CustodyConflict

                        try:
                            paths = await opened.enter_async_context(
                                self._attachments.selected_files(
                                    tuple(file for _, file in files)
                                )
                            )
                        except (CustodyConflict, OSError, WorkspaceError):
                            return WireFailure(
                                code="attachment_unavailable", dispatch="not_sent"
                            )
                        for (field, _), path in zip(files, paths, strict=True):
                            argv.extend(("--attach", f"{field}={path}"))
                    receipt = await self.call(
                        [*argv, "--stdin"],
                        WireAnswerReceipt,
                        text=response,
                        write=True,
                        deadline_seconds=AGENT_UPLOAD_SECONDS
                        if files
                        else AGENT_CALL_SECONDS,
                    )
            else:
                submission: dict[str, object] = {"decision": "dismiss"}
                uploads = ()
                if isinstance(answer, MessageReply):
                    submission = {
                        "decision": "answer",
                        "mode": answer.mode,
                        "fields": [
                            {
                                "ordinal": f.ordinal,
                                "values": f.values,
                                "attachmentCount": len(f.attachments),
                            }
                            for f in answer.fields
                        ],
                    }
                    uploads = tuple(
                        part for field in answer.fields for part in field.attachments
                    )
                receipt = await self.call_with_files(
                    [*argv, "--stdin"],
                    WireMessageAnswerReceipt,
                    json.dumps(submission, ensure_ascii=False),
                    uploads,
                )
            if isinstance(receipt, WireFailure) and receipt.ref not in {None, ref}:
                raise ValueError("answer failure changed its reference")
            return receipt
        if isinstance(value, AgentActionInput):
            if value.operation == SIDE_CHAT_OPERATION:
                environment = captured.managed_environment_id
                if environment is None:
                    raise RuntimeError("side chat lacks its captured environment")
                return await self.call(
                    [
                        "side-chat",
                        "--ref",
                        captured.ref,
                        "--id",
                        str(action_id),
                        "--epoch",
                        str(epoch),
                        "--review-target",
                        actor.model_dump_json(),
                        "--environment-id",
                        environment,
                        *(["--turn", value.targetId] if value.targetId else []),
                        *(["--observe"] if observe else []),
                    ],
                    WireSideChatReceipt,
                    write=not observe,
                )
            argv = ["action", *address, "--id", str(action_id)]
            if observe:
                return await self.call([*argv, "--observe"], WireManagedReceipt)
            if value.operation in MCP_CALLBACK_OPERATIONS:
                handoff = self.mcp_callbacks.reserve(
                    actor,
                    epoch,
                    value.operation,
                    value.targetId,
                    value.callback_ref,
                    action_id,
                )
                if handoff is None:
                    return WireFailure(
                        code="mcp_callback_unavailable", dispatch="not_sent"
                    )
                key, callback = handoff
                not_sent = False
                try:
                    argument = AgentActionArgument(key="callbackUrl", text=callback)
                    live = value.model_copy(update={"arguments": (argument,)})
                    result = await self.call(
                        [*argv, "--stdin"],
                        WireManagedReceipt,
                        text=live.body(),
                        write=True,
                    )
                    not_sent = (
                        isinstance(result, WireFailure)
                        and result.dispatch == "not_sent"
                        and result.actionId in (None, action_id)
                    )
                    return result
                finally:
                    self.mcp_callbacks.settle(key, action_id, not_sent=not_sent)
            text = value.body()
            parts = value.queue_parts()
            if parts is not None:
                body = json.loads(text)
                del body["arguments"]["attachmentSources"]
                if not parts:
                    body["arguments"]["attachments"] = []
                text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
            return await self.call_with_files(
                [*argv, "--stdin"], WireManagedReceipt, text, parts or ()
            )
        else:
            if observe:
                raise ValueError("managed send observation requires its exact subject")
            if (
                value.mode != "queue"
                or value.task_references
                or value.freshContext
                or value.compactBeforeSend
                or value.composer_command
            ):
                return WireFailure(
                    code="orchestration_payload_unsupported", dispatch="not_sent"
                )
            subject = captured.input_subject(action_id)
            if subject is None:
                return WireFailure(
                    code="saved_authority_unavailable", dispatch="not_sent"
                )
            return await self.submit_managed_input(
                subject, value.text, value.attachments, value.thread_references
            )

    async def _managed_write(
        self,
        operation: str,
        value: AgentSendInput | AgentActionInput | AgentAnswerInput,
        context: ExecutionContext,
    ) -> HandlerSuccess[AgentManagedResult]:
        captured = await self._target(value, context)
        action_id = self._effect_id(context)
        try:
            observed = await self._managed_call(
                value, captured, action_id, observe=False
            )
        except AgentOutcomeUnknown:
            observed = WireFailure(
                code="unavailable", dispatch="unknown", actionId=action_id
            )
        return await self._receipt(
            operation, value, observed, context, AgentManagedResult, capture=captured
        )

    async def send(
        self, value: AgentSendInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentManagedResult]:
        async with asyncio.timeout(None if value.attachments else AGENT_WRITE_SECONDS):
            return await self._managed_write("send", value, context)

    async def action(
        self, value: AgentActionInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentManagedResult]:
        async with asyncio.timeout(
            None if value.queue_parts() else AGENT_WRITE_SECONDS
        ):
            return await self._managed_write("action", value, context)

    async def answer(
        self, value: AgentAnswerInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentManagedResult]:
        return await self._managed_write("answer", value, context)

    async def observe(
        self, value: AgentObserveInput, context: ExecutionContext | None = None
    ) -> HandlerSuccess[AgentManagedResult]:
        from jarvis.agent_tools import AGENT_INPUT_TYPES

        stored = await self._actions.get(
            value.actionId, source_conversation_id=self.source_conversation_id
        )
        if (
            stored is None
            or not stored.attempts
            or stored.tool_name.removeprefix("agent.") not in AGENT_MANAGED_WRITES
            or stored.execution_contract.implementation_revision
            != agent_implementation(ToolId(stored.tool_name))
            or (captured := stored.agent_target) is None
            or captured.managed_actor is None
        ):
            self._failure(WireFailure(code="action_not_found", dispatch="not_sent"))
        operation = stored.tool_name.removeprefix("agent.")
        original = AGENT_INPUT_TYPES[operation].model_validate(stored.payload)
        assert isinstance(
            original, AgentSendInput | AgentActionInput | AgentAnswerInput
        )
        if isinstance(original, AgentSendInput):
            subject = captured.input_subject(value.actionId)
            if subject is None:
                self._failure(
                    WireFailure(code="saved_authority_unavailable", dispatch="not_sent")
                )
            read = await self.wait(AgentWaitInput(subject=subject.ref()))
            event = read.value
            return HandlerSuccess(
                AgentManagedResult.model_validate(
                    {
                        "target": original.target,
                        "actionId": value.actionId,
                        "subject": subject.ref(),
                        "state": event.progress or event.state,
                        "reason": event.reason,
                        "actualRoot": event.binding.receivingTurn
                        if event.binding
                        else None,
                        "acceptedItem": event.binding.acceptedItem
                        if event.binding
                        else None,
                    }
                ),
                actual_attempts=1,
            )
        handle = original.handle if isinstance(original, AgentAnswerInput) else None
        is_message = isinstance(original, AgentAnswerInput) and original.is_message
        request_handle = None if is_message else handle
        question_id = handle if is_message else None
        if stored.result is not None and isinstance(
            saved := stored.result.get("tool_result", stored.result), dict
        ):
            result = cast(dict[str, object], saved)
            if stored.status == "succeeded" and result.get("type") == "Success":
                try:
                    prior = AgentManagedResult.model_validate(result.get("value"))
                    if (
                        isinstance(original, AgentAnswerInput)
                        or original.operation == SIDE_CHAT_OPERATION
                    ):
                        evidence = validate_stored_agent_evidence(
                            operation, stored.result.get("control")
                        )
                        if prior != classify_agent_receipt(
                            operation,
                            original,
                            evidence.observed,
                            capture=captured,
                            action_id=value.actionId,
                        ):
                            raise ValueError("saved result lacks its bound receipt")
                except ValueError:
                    pass
                else:
                    if (
                        prior.actionId == value.actionId
                        and prior.target == captured.target
                        and prior.requestHandle == request_handle
                        and prior.questionId == question_id
                        and prior.state
                        not in {"queued", "claimed", "unknown", "recorded", "writing"}
                    ):
                        return HandlerSuccess(prior, actual_attempts=0)
            elif (
                stored.status == "failed"
                and isinstance(failed := result.get("error"), dict)
                and cast(dict[str, object], failed).get("type") == "AgentFailure"
            ):
                error = AgentError.model_validate(failed)
                if error.dispatch == "not_sent":
                    return HandlerSuccess(
                        AgentManagedResult(
                            actionId=value.actionId,
                            target=captured.target,
                            state="not_sent",
                            requestHandle=request_handle,
                            questionId=question_id,
                            reason=error.code,
                        ),
                        actual_attempts=0,
                    )
        try:
            observed = await self._managed_call(
                original, captured, value.actionId, observe=True
            )
            result = classify_agent_receipt(
                operation,
                original,
                observed,
                capture=captured,
                action_id=value.actionId,
            )
        except ValueError:
            reason = "managed_receipt_mismatch"
        else:
            if isinstance(result, AgentManagedResult):
                return HandlerSuccess(result, actual_attempts=1)
            # A failed lookup says nothing about whether the original write ran.
            reason = observed.code if isinstance(observed, WireFailure) else None
        return HandlerSuccess(
            AgentManagedResult(
                actionId=value.actionId,
                target=captured.target,
                state="unknown",
                requestHandle=request_handle,
                questionId=question_id,
                reason=reason,
            ),
            actual_attempts=1,
        )

    async def text(
        self, value: AgentTextInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentControlResult]:
        return await self._write("text", value, context, text=value.text)

    async def keys(
        self, value: AgentKeysInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentControlResult]:
        return await self._write("keys", value, context, keys=value.keys)

    async def stop_assignment(
        self, value: AgentStopAssignmentInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentStopAssignmentReceipt]:
        action_id = self._effect_id(context)
        stored = await self._actions.get(
            action_id, source_conversation_id=self.source_conversation_id
        )
        if stored is None or stored.payload.get("job_id") != str(value.job_id):
            raise RuntimeError("assignment stop lacks its frozen action and target")
        if ref := stored.agent_placement.stop_subject:
            selected = ManagedSubject.parse(ref)
            key = selected.root.key.model_copy(update={"id": str(action_id)})
            response = await self.call(
                ["stop", ref, "--id", key.key()], WireOrchestrationStop, write=True
            )
            return await self._receipt(
                "stop_assignment",
                value,
                response
                if isinstance(response, WireFailure)
                else ManagedStopEvidence(selected=ref, key=key, receipt=response),
                context,
                AgentStopAssignmentReceipt,
                placement=stored.agent_placement,
            )
        if stored.agent_placement.native_account is None:
            raise RuntimeError("native stop lacks its enrolled account")
        # The pinned host has only a before-contact refusal. Any other reply
        # leaves a billed-once stop unresolved, with no terminal-key retry.
        response = await self.call(
            [
                "stop",
                "--machine-id",
                stored.agent_placement.machine_id,
                "--assignment-id",
                str(value.job_id),
                "--id",
                str(action_id),
            ],
            AgentStopAssignmentReceipt,
            write=True,
        )
        if not isinstance(response, WireFailure):
            raise AgentOutcomeUnknown(
                "native assignment stop has no qualified success receipt"
            )
        if response.actionId not in {None, action_id}:
            raise AgentOutcomeUnknown("native assignment stop changed its action id")
        await self._stage(context, response)
        if response.dispatch == "unknown":
            raise AgentOutcomeUnknown("native assignment stop outcome is unknown")
        self._failure(response)

    async def stop(
        self, value: AgentStopInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentControlResult]:
        capture = await self._target(value, context)
        if not capture.managed:
            if value.scope is not None:
                self._failure(
                    WireFailure(code="scope_changed", dispatch="not_sent"),
                    target=value.target,
                )
            return await self._write("stop", value, context)
        subject = capture.input_subject(self._effect_id(context))
        if subject is None or not value.scope:
            self._failure(
                WireFailure(code="exact_stop_scope_required", dispatch="not_sent"),
                target=value.target,
            )
        if value.scope.startswith(("in/", "task/")):
            valid = ManagedSubject.parse(value.scope).address == subject.address
        elif value.scope.startswith("turn/"):
            parts = value.scope.split("/")
            valid = (
                len(parts) == 4
                and parts[1] == subject.address.ref()
                and parts[2] == str(capture.managed_epoch)
                and bool(parts[3])
            )
        else:
            valid = capture.live is not None and value.scope == capture.live
        if not valid:
            self._failure(
                WireFailure(code="scope_changed", dispatch="not_sent"),
                target=value.target,
            )
        key = subject.root.key
        stopped = await self.call(
            ["stop", value.scope, "--id", key.key()], WireOrchestrationStop, write=True
        )
        return await self._receipt(
            "stop",
            value,
            stopped
            if isinstance(stopped, WireFailure)
            else ManagedStopEvidence(selected=value.scope, key=key, receipt=stopped),
            context,
            AgentControlResult,
            capture=capture,
        )

    async def close(
        self, value: AgentCloseInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentCloseResult]:
        captured = await self._target(value, context)
        if captured.close_ref is None:
            self._failure(
                WireFailure(
                    code="current_close_reference_unavailable", dispatch="not_sent"
                ),
                target=value.target,
            )
        result = await self.call(
            [
                "close",
                "--ref",
                captured.close_ref,
                *(["--terminal-only"] if value.terminal_only else []),
            ],
            WireCloseReport,
            write=True,
        )
        try:
            receipt = (
                result.receipt(captured, value.terminal_only)
                if isinstance(result, WireCloseReport)
                else result
            )
        except ValueError as exc:
            raise AgentOutcomeUnknown("invalid close report; not replayed") from exc
        return await self._receipt(
            "close", value, receipt, context, AgentCloseResult, capture=captured
        )

    async def delegate(
        self, value: AgentDelegateInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentDelegateReceipt]:
        receipt = await self._actions.register_delegation(self._effect_id(context))
        return HandlerSuccess(receipt, actual_attempts=0)
