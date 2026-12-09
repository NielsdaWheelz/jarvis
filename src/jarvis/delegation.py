"""Observe attributed Skid assignments and commit answers before acknowledging."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable, Coroutine
from typing import TYPE_CHECKING, Any
from uuid import UUID

from llm_agent_kernel import CancellationToken
from llm_tools.content import utf8_slice

from jarvis.agent_tools import (
    AGENT_CALL_SECONDS,
    AgentDelegateInput,
    AgentDelegateReceipt,
    AgentTarget,
    DelegationResult,
    DelegationState,
    JobOutcome,
    JobTerminal,
    LifecycleOperation,
    ManagedAddress,
    ManagedSubject,
    NativeProgress,
    NativeResultRead,
    NativeResultSeal,
    WireFailure,
    WireManagedAck,
    WireNativeLaunch,
    WireNativeResult,
    WireOrchestrationAck,
    WireOrchestrationResult,
    WireOrchestrationStart,
)

if TYPE_CHECKING:
    from llm_tools import FrozenToolPlan

    from jarvis.actions import ActionStore, StoredAction
    from jarvis.agent_control import AgentController


def delegation_evidence(
    receipt: AgentDelegateReceipt,
    target: AgentTarget | None,
    outcome: JobOutcome | None,
) -> dict[str, object]:
    """Render the public result for both receipt reads and result wakes."""
    value: dict[str, object] = receipt.model_dump(mode="json")
    if target is not None:
        value["terminal"] = target.model_dump(mode="json")
    if outcome is None:
        return value
    value["state"] = outcome.state
    if outcome.reason is not None:
        value["reason"] = outcome.reason
    if outcome.answer is not None:
        answer = outcome.answer.encode()
        if len(answer) <= 8_192:
            value["answer"] = outcome.answer
        else:
            preview = utf8_slice(answer, 0, 8_192).decode()
            value["answer_preview"] = preview
            value["answer_shortened"] = True
            value["read_selection"] = {
                "kind": "worker_answer",
                "job_id": str(receipt.job_id),
                "offset": 0,
                "max_bytes": 32_768,
                "expected_digest": None,
            }
    return value


async def _until_stopped[T](
    operation: Coroutine[Any, Any, T], cancellation: CancellationToken
) -> T | None:
    running = asyncio.create_task(operation)
    stopped = asyncio.create_task(cancellation.wait())
    try:
        done, _ = await asyncio.wait(
            {running, stopped}, return_when=asyncio.FIRST_COMPLETED
        )
        if running in done:
            return running.result()
        return None
    finally:
        for task in (running, stopped):
            task.cancel()
        await asyncio.gather(running, stopped, return_exceptions=True)


class Delegations:
    def __init__(
        self, skid: AgentController, actions: ActionStore, source_conversation_id: str
    ) -> None:
        self._skid = skid
        self._actions = actions
        self._scope = source_conversation_id
        self._changed = asyncio.Event()

    def notify_changed(self) -> None:
        self._changed.set()

    async def run(
        self,
        cancellation: CancellationToken,
        *,
        paused: Callable[[], Awaitable[bool]],
        plan: FrozenToolPlan,
        on_event: Callable[[], None],
    ) -> None:
        from jarvis.write_dispatch import require_current_action_binding

        tasks: dict[UUID, tuple[asyncio.Task[None], CancellationToken]] = {}
        try:
            while not cancellation.cancelled:
                self._changed.clear()
                for job_id, (task, _) in tuple(tasks.items()):
                    if task.done():
                        task.result()
                        del tasks[job_id]
                if await paused():
                    for _, token in tasks.values():
                        token.cancel()
                else:
                    for stored in await self._actions.active_delegations(
                        source_conversation_id=self._scope
                    ):
                        if stored.id in tasks:
                            continue
                        require_current_action_binding(stored, plan)
                        token = CancellationToken()
                        task = asyncio.create_task(
                            self._observe(stored, token, on_event),
                            name=f"jarvis-delegation-{stored.id}",
                        )
                        task.add_done_callback(lambda _: self._changed.set())
                        tasks[stored.id] = (task, token)
                await _until_stopped(self._changed.wait(), cancellation)
        finally:
            for _, token in tasks.values():
                token.cancel()
            for result in await asyncio.gather(
                *(task for task, _ in tasks.values()), return_exceptions=True
            ):
                if isinstance(result, BaseException):
                    raise result

    async def _observe(
        self,
        stored: StoredAction,
        cancellation: CancellationToken,
        on_event: Callable[[], None],
    ) -> None:
        from jarvis.actions import delegation_state, is_registered_delegation
        from jarvis.agent_control import AgentOutcomeUnknown

        state = delegation_state(stored)
        placement = stored.agent_placement
        if state.outcome is not None:
            if state.ack_pending:
                await self._acknowledge(stored, state, cancellation)
            return
        request = AgentDelegateInput.model_validate(stored.payload)
        first = state.submission == "unentered"
        if first and not await self._actions.enter_delegation_submission(
            stored.id, source_conversation_id=self._scope
        ):
            return
        if cancellation.cancelled:
            return

        async def finish(result: DelegationResult) -> None:
            committed = await self._actions.finish_delegation(
                stored.id, result, source_conversation_id=self._scope
            )
            if committed is not None:
                on_event()
                if committed.ack_pending:
                    await self._acknowledge(stored, committed, cancellation)

        if placement.native_account is not None:
            await self._observe_native(
                stored,
                request,
                first,
                state.attention_cursor,
                cancellation,
                on_event,
                finish,
            )
            return

        authority, subject = placement.lifecycle, state.managed.subject
        if authority is None:
            await finish(
                JobOutcome(state="failed", reason="original_launch_scope_unavailable")
            )
            return
        if subject is None:
            saved = None
            if captured := stored.agent_target:
                if captured.managed_actor is not None:
                    conversation = captured.managed_actor.conversation.model_dump()
                    saved = ManagedAddress.model_validate(
                        {
                            "host": authority.host,
                            "enrollment": authority.enrollment,
                            "conversation": conversation,
                        }
                    )
            elif request.after is not None:
                prior = await self._actions.get(
                    request.after, source_conversation_id=self._scope
                )
                if prior is not None and is_registered_delegation(prior):
                    original = delegation_state(prior).managed.subject
                    if (
                        original is not None
                        and original.address.host == authority.host
                        and original.address.enrollment == authority.enrollment
                    ):
                        saved = original.address
            else:
                launch_id = state.managed.launch_id
                if launch_id is None or request.profile is None:
                    await finish(
                        JobOutcome(
                            state="failed", reason="original_launch_scope_unavailable"
                        )
                    )
                    return
                launch_key = placement.observe_operation(launch_id)
                base = [
                    "start",
                    "--machine-id",
                    placement.machine_id,
                    "--id",
                    launch_key,
                ]
                # Attachments and references belong to the saved send command.
                prompted = not (request.attachments or request.thread_references)
                args = [*base, "--interface", "managed", "--profile", request.profile]
                if request.scratch:
                    args.append("--scratch")
                elif request.cwd:
                    args.extend(["--cwd", request.cwd])
                for flag, field in (
                    ("--model", request.model),
                    ("--effort", request.effort),
                ):
                    if field is not None:
                        args.extend([flag, field])
                if prompted:
                    args.append("--stdin")
                submit = first
                while not cancellation.cancelled:
                    try:
                        opened = await _until_stopped(
                            self._skid.call(
                                args if submit else [*base, "--observe"],
                                WireOrchestrationStart,
                                text=request.brief if prompted and submit else None,
                                write=submit,
                            ),
                            cancellation,
                        )
                    except AgentOutcomeUnknown:
                        opened = WireFailure(
                            code="launch_unresolved", dispatch="unknown"
                        )
                    if opened is None:
                        return
                    if isinstance(opened, WireFailure):
                        if submit and opened.dispatch == "not_sent":
                            await finish(JobOutcome(state="failed", reason=opened.code))
                            return
                    else:
                        result = opened.root
                        birth = result.launch
                        if birth.receipt.operation.key() != launch_key or (
                            birth.saved is not None
                            and (
                                birth.saved.host != placement.machine_id
                                or birth.saved.enrollment != authority.enrollment
                            )
                        ):
                            raise ValueError(
                                "managed birth changed its selected operation or host"
                            )
                        if birth.receipt.phase in ("refused", "canceled", "ended"):
                            await finish(
                                JobOutcome(
                                    state="failed",
                                    reason=birth.receipt.reason or birth.receipt.phase,
                                )
                            )
                            return
                        if hasattr(result, "firstInput"):
                            if result.kind != "prompted" or not prompted:
                                raise ValueError(
                                    "external launch returned an unrequested task"
                                )
                            subject = result.firstInput.subject
                            await self._actions.bind_managed_subject(
                                stored.id, subject, source_conversation_id=self._scope
                            )
                            break
                        if (
                            birth.saved is not None
                            and not prompted
                            and birth.receipt.phase == "opened"
                        ):
                            saved = birth.saved
                            break
                    submit = False
                    await _until_stopped(asyncio.sleep(2), cancellation)
                else:
                    return
            if subject is None:
                if saved is None:
                    await finish(
                        JobOutcome(
                            state="failed", reason="saved_conversation_unavailable"
                        )
                    )
                    return
                key = LifecycleOperation(
                    storeIncarnation=authority.storeIncarnation, id=str(stored.id)
                )
                subject = ManagedSubject.input(saved, key)
                await self._actions.bind_managed_subject(
                    stored.id, subject, source_conversation_id=self._scope
                )
                try:
                    receipt = await _until_stopped(
                        self._skid.submit_managed_input(
                            subject,
                            request.brief,
                            request.attachments,
                            request.thread_references,
                        ),
                        cancellation,
                    )
                    if receipt is None:
                        return
                    if isinstance(receipt, WireFailure):
                        if receipt.dispatch == "not_sent":
                            await finish(
                                JobOutcome(state="failed", reason=receipt.code)
                            )
                            return
                    elif receipt.subject != subject:
                        raise ValueError("sender received another assignment")
                except AgentOutcomeUnknown:
                    pass  # The precommitted subject owns recovery.

        ref = subject.ref()
        while not cancellation.cancelled:
            event = await _until_stopped(
                self._skid.wait_for_managed_work(subject, 30, deadline_seconds=45),
                cancellation,
            )
            if event is None:
                return
            if not isinstance(event, WireFailure):
                observed = event.root
                if observed.kind == "timed_out":
                    continue
                if observed.kind == "done":
                    if observed.outcome.kind != "answered":
                        await finish(
                            JobOutcome(
                                state="interrupted"
                                if observed.outcome.kind == "interrupted"
                                else "failed",
                                reason=observed.outcome.reason,
                            )
                        )
                        return
                    result = await _until_stopped(
                        self._skid.call(["result", ref], WireOrchestrationResult),
                        cancellation,
                    )
                    if result is None:
                        return
                    if not isinstance(result, WireFailure):
                        seal = result.manifest
                        if (
                            seal.subject != subject
                            or seal.result.state != observed.outcome.kind
                        ):
                            raise ValueError(
                                "result differs from the observed assignment"
                            )
                        await finish(result)
                        return
                elif observed.kind in ("retired", "disposed", "missing", "unresolved"):
                    await finish(
                        JobOutcome(
                            state="unknown",
                            reason=getattr(observed, "reason", observed.kind),
                        )
                    )
                    return
                elif observed.kind in ("needs_answer", "blocked"):
                    if await self._actions.publish_managed_attention(
                        stored.id, event, source_conversation_id=self._scope
                    ):
                        on_event()
            await _until_stopped(asyncio.sleep(2), cancellation)

    async def _acknowledge(
        self,
        stored: StoredAction,
        state: DelegationState,
        cancellation: CancellationToken,
    ) -> None:
        from jarvis.agent_control import AgentOutcomeUnknown

        seal = state.native_result or state.managed.manifest
        if seal is None:
            # A legacy result must be drained under its original protocol.
            await cancellation.wait()
            return
        native = isinstance(seal, NativeResultSeal)
        if native:
            assert state.outcome is not None
            address = [
                "--assignment-id",
                str(stored.id),
                "--machine-id",
                stored.agent_placement.machine_id,
            ]
            text = json.dumps(
                {
                    **seal.model_dump(mode="json", exclude_none=True),
                    "answer": state.outcome.answer or "",
                },
                ensure_ascii=False,
            )
            model, expected, delay, deadline = WireManagedAck, seal.actionId, 1.0, 305
        else:
            address = [seal.subject.ref()]
            text = seal.model_dump_json(exclude_none=True)
            model, expected, delay, deadline = (
                WireOrchestrationAck,
                seal.subject,
                2.0,
                AGENT_CALL_SECONDS,
            )
        while not cancellation.cancelled:
            try:
                ack = await _until_stopped(
                    self._skid.call(
                        ["ack", *address, "--stdin"],
                        model,
                        text=text,
                        write=not native,
                        deadline_seconds=deadline,
                    ),
                    cancellation,
                )
            except AgentOutcomeUnknown:
                ack = None
            match ack:
                case (
                    WireManagedAck(actionId=key) | WireOrchestrationAck(subject=key)
                ) if key == expected:
                    await self._actions.acknowledge_delegation(stored.id)
                    return
                case _:
                    await _until_stopped(asyncio.sleep(delay), cancellation)
                    if native:
                        delay = min(delay * 2, 30.0)

    async def _observe_native(
        self,
        stored: StoredAction,
        request: AgentDelegateInput,
        submit: bool,
        cursor: int,
        cancellation: CancellationToken,
        on_event: Callable[[], None],
        finish: Callable[[JobOutcome | WireNativeResult], Awaitable[None]],
    ) -> None:
        from jarvis.agent_control import AgentOutcomeUnknown

        placement = stored.agent_placement
        job_id = str(stored.id)
        launch_id = UUID(
            bytes=hashlib.sha256(
                ("skid workflow native assignment\0" + job_id).encode()
            ).digest()[:16]
        )

        scoped_launch = placement.observe_operation(launch_id)
        if placement.lifecycle is None:
            submit = False
        address = [
            "--machine-id",
            placement.machine_id,
            "--assignment-id",
            job_id,
            "--id",
            scoped_launch,
        ]

        grant = placement.native_research
        assert grant is not None and request.profile and request.cwd
        if submit and grant != self._skid.native_research_grant:
            await finish(
                JobOutcome(state="failed", reason="native_research_not_enrolled")
            )
            return
        options = [
            "--profile",
            request.profile,
            "--expected-account",
            grant.account,
            "--cwd",
            request.cwd,
            "--stdin",
        ]
        for flag, value in (("--model", request.model), ("--effort", request.effort)):
            if value is not None:
                options.extend([flag, value])
        body = (
            await self._skid.native_assignment_body(request, grant) if submit else None
        )
        if isinstance(body, WireFailure):
            await finish(JobOutcome(state="failed", reason=body.code))
            return
        delay = 1.0
        while not cancellation.cancelled:
            try:
                receipt = await _until_stopped(
                    self._skid.call(
                        ["start", *address, *(options if submit else ["--observe"])],
                        WireNativeLaunch,
                        text=body if submit else None,
                        write=submit,
                    ),
                    cancellation,
                )
            except AgentOutcomeUnknown:
                receipt = WireFailure(code="unavailable", dispatch="unknown")
            if receipt is None:
                return
            if isinstance(receipt, WireFailure):
                if submit and receipt.dispatch == "not_sent":
                    await finish(JobOutcome(state="failed", reason=receipt.code))
                    return
                if receipt.code == "native_protocol_invalid":
                    await finish(JobOutcome(state="unknown", reason=receipt.code))
                    return
                if not submit and receipt.code == "OperationUnobserved":
                    await finish(
                        JobOutcome(state="unknown", reason="native_claim_unobserved")
                    )
                    return
            elif (
                not receipt.matches_launch(scoped_launch, placement)
                or receipt.nativeInput.inputId != job_id
            ):
                await finish(JobOutcome(state="unknown", reason="native_birth_unbound"))
                return
            elif receipt.state == "unknown":
                await finish(
                    JobOutcome(
                        state="unknown", reason=receipt.reason or "native_birth_unknown"
                    )
                )
                return
            elif receipt.state == "refused":
                await finish(
                    JobOutcome(
                        state="failed", reason=receipt.reason or "launch_refused"
                    )
                )
                return
            elif receipt.state in {"created", "reattached"}:
                assert receipt.ref is not None and receipt.handle is not None
                terminal = JobTerminal(
                    terminal=receipt.ref,
                    handle=receipt.terminal_handle(),
                    live=receipt.handle,
                )
                if await self._actions.record_native_terminal(
                    stored.id,
                    terminal,
                    receipt.assignment,
                    source_conversation_id=self._scope,
                ):
                    break
                await finish(JobOutcome(state="unknown", reason="native_birth_unbound"))
                return
            submit = False
            await _until_stopped(asyncio.sleep(delay), cancellation)
            delay = min(delay * 2, 30.0)
        else:
            return
        delay = 1.0
        missing_at: int | None = None
        while not cancellation.cancelled:
            read = await _until_stopped(
                self._skid.call(
                    [
                        "result",
                        "--assignment-id",
                        job_id,
                        "--machine-id",
                        placement.machine_id,
                        "--after-attention",
                        str(cursor),
                    ],
                    NativeResultRead,
                    deadline_seconds=305,
                ),
                cancellation,
            )
            if read is None:
                return
            if isinstance(read, WireFailure):
                if read.code in {"AssignmentRefused", "AssignmentUnresolved"}:
                    if read.actionId != stored.id or not read.reason:
                        await finish(
                            JobOutcome(state="unknown", reason="native_failure_unbound")
                        )
                    else:
                        await finish(
                            JobOutcome(
                                state="failed"
                                if read.code == "AssignmentRefused"
                                else "unknown",
                                reason=read.reason,
                            )
                        )
                    return
                if read.code in {
                    "JobAcknowledged",
                    "JobNotFound",
                    "ReviewNotFound",
                    "JobConflict",
                    "result_invalid",
                    "native_protocol_invalid",
                }:
                    await finish(JobOutcome(state="unknown", reason=read.code))
                    return
            elif isinstance(value := read.root, NativeProgress):
                if not value.follows(cursor) or any(
                    n.paneRef != terminal.terminal for n in value.notices
                ):
                    await finish(
                        JobOutcome(state="unknown", reason="native_progress_invalid")
                    )
                    return
                if value.notices:
                    cursor = await self._actions.publish_delegation_notices(
                        stored.id,
                        source_conversation_id=self._scope,
                        after=cursor,
                        page=value,
                    )
                    on_event()
                    delay = 1.0
                    missing_at = None
                    continue
                if missing_at == cursor:
                    await finish(
                        JobOutcome(state="unknown", reason="native_notice_missing")
                    )
                    return
            else:
                if value.noticeCount > cursor and missing_at != cursor:
                    # A notice arrived between the host's progress and final reads.
                    missing_at = cursor
                    continue
                if (
                    value.noticeCount != cursor
                    or value.actionId != stored.id
                    or value.assignment.inputId != job_id
                    or value.actualRoot != value.assignment.actualRoot
                    or not value.matches(value.answer)
                ):
                    await finish(
                        JobOutcome(state="unknown", reason="native_result_unverifiable")
                    )
                    return
                observed = await _until_stopped(
                    self._skid.call(["start", *address, "--observe"], WireNativeLaunch),
                    cancellation,
                )
                if observed is None:
                    return
                if isinstance(observed, WireNativeLaunch):
                    if (
                        not observed.matches_launch(scoped_launch, placement)
                        or observed.ref != terminal.terminal
                        or observed.handle != terminal.live
                        or observed.assignment != value.assignment
                        or not await self._actions.record_native_terminal(
                            stored.id,
                            terminal,
                            observed.assignment,
                            source_conversation_id=self._scope,
                        )
                    ):
                        await finish(
                            JobOutcome(state="unknown", reason="native_result_unbound")
                        )
                        return
                    await finish(value)
                    return
                if observed.code == "native_protocol_invalid":
                    await finish(JobOutcome(state="unknown", reason=observed.code))
                    return
            await _until_stopped(asyncio.sleep(delay), cancellation)
            delay = min(delay * 2, 30.0)
