"""Observe attributed Skid assignments and commit answers before acknowledging."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable, Coroutine
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid5

from llm_agent_kernel import CancellationToken
from llm_tools.content import utf8_slice

from jarvis.agent_tools import (
    AgentDelegateInput,
    AgentDelegateReceipt,
    AgentMachineId,
    AgentPlacement,
    AgentTarget,
    JobOutcome,
    JobTerminal,
    ManagedResultSeal,
    NativeProgress,
    NativeResultRead,
    NativeResultSeal,
    ObservedSession,
    WireFailure,
    WireManagedAck,
    WireManagedLaunch,
    WireManagedReceipt,
    WireManagedResult,
    WireManagedView,
    WireNativeLaunch,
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
        managed = state.managed
        machine_id = stored.agent_placement.machine_id
        address = [str(stored.id), "--machine-id", machine_id]
        if state.outcome is not None:
            seal = state.native_result or managed.result
            if state.ack_pending and seal is not None:
                await self._ack_result(
                    address, seal, state.outcome.answer or "", cancellation
                )
            return

        async def finish(
            outcome: JobOutcome, seal: ManagedResultSeal | None = None
        ) -> None:
            await self._actions.finish_delegation(
                stored.id,
                outcome,
                terminal=None,
                acknowledge=seal is not None,
                managed_result=seal,
                source_conversation_id=self._scope,
            )
            on_event()

        request = AgentDelegateInput.model_validate(stored.payload)
        first_launch = state.submission == "unentered"
        if first_launch and not await self._actions.enter_delegation_submission(
            stored.id, source_conversation_id=self._scope, only_unentered=True
        ):
            return
        if cancellation.cancelled:
            return
        if stored.agent_placement.native_account is not None:
            await self._observe_native(
                stored,
                request,
                first_launch,
                state.attention_cursor,
                cancellation,
                on_event,
            )
            return
        conversation, terminal, epoch = (
            managed.conversation,
            state.terminal,
            managed.input_epoch,
        )
        captured = stored.agent_target
        actor = None if captured is None else captured.managed_actor
        first_send = terminal is None
        original_launch_id = managed.launch_id
        if terminal is None and captured is not None:
            assert actor is not None and captured.managed_epoch is not None
            conversation, epoch = actor.conversation, captured.managed_epoch
            terminal = JobTerminal(terminal=captured.ref, handle=captured.target.handle)
        elif terminal is None:
            if request.after is not None:
                prior = await self._actions.get(
                    request.after, source_conversation_id=self._scope
                )
                if (
                    prior is None
                    or not is_registered_delegation(prior)
                    or prior.agent_placement.machine_id != machine_id
                ):
                    await finish(
                        JobOutcome(state="failed", reason="conversation_unavailable")
                    )
                    return
                source = delegation_state(prior)
                conversation, terminal = source.managed.conversation, source.terminal
                original_launch_id = source.managed.launch_id
                if conversation is None or terminal is None:
                    await finish(
                        JobOutcome(state="failed", reason="conversation_unavailable")
                    )
                    return
                view = await self._managed_view(machine_id, terminal, cancellation)
                if (
                    isinstance(view, WireFailure)
                    and view.code == "conversation_unavailable"
                    and original_launch_id is not None
                ):
                    prior_operation = prior.agent_placement.observe_operation(
                        original_launch_id
                    )
                    reopened = await self._launch_terminal(
                        stored.agent_placement,
                        uuid5(stored.id, "skid managed launch"),
                        [
                            "--resume-from",
                            prior_operation,
                            "--conversation",
                            conversation.model_dump_json(),
                        ],
                        first_launch,
                        cancellation,
                    )
                    if reopened is None:
                        return
                    if isinstance(reopened, WireFailure):
                        await finish(JobOutcome(state="failed", reason=reopened.code))
                        return
                    terminal = reopened
                    view = await self._managed_view(machine_id, terminal, cancellation)
            else:
                assert original_launch_id is not None
                assert request.profile is not None
                flags = ["--profile", request.profile]
                if request.scratch:
                    flags.append("--scratch")
                else:
                    assert request.cwd is not None
                    flags.extend(["--cwd", request.cwd])
                for flag, value in (
                    ("--model", request.model),
                    ("--effort", request.effort),
                ):
                    if value is not None:
                        flags += [flag, value]
                opened = await self._launch_terminal(
                    stored.agent_placement,
                    original_launch_id,
                    flags,
                    first_launch,
                    cancellation,
                )
                if opened is None:
                    return
                if isinstance(opened, WireFailure):
                    await finish(JobOutcome(state="failed", reason=opened.code))
                    return
                terminal = opened
                view = await self._managed_view(machine_id, terminal, cancellation)
            if view is None:
                return
            if isinstance(view, WireFailure):
                await finish(JobOutcome(state="failed", reason=view.code))
                return
            if conversation is not None and view.target.conversation != conversation:
                await finish(
                    JobOutcome(state="failed", reason="conversation_unavailable")
                )
                return
            conversation, epoch = view.target.conversation, view.epoch
        assert conversation is not None
        if first_send:
            if not await self._actions.prepare_managed_input(
                stored.id,
                terminal,
                conversation,
                epoch=epoch,
                original_launch_id=original_launch_id,
                source_conversation_id=self._scope,
            ):
                return
        root = managed.actual_root
        command = [
            "send",
            "--ref",
            terminal.live or terminal.terminal,
            "--id",
            str(stored.id),
            "--conversation",
            conversation.model_dump_json(),
        ]
        if epoch is not None:
            command += ["--epoch", str(epoch)]
        if actor is not None:
            command += ["--review-target", actor.model_dump_json()]
        send = [*command, "--mode", request.mode, "--want-result", "--stdin"]
        for reference in request.thread_references:
            send += ["--thread-reference", reference.model_dump_json()]
        delay = 1.0
        while root is None and not cancellation.cancelled:
            try:
                if first_send and request.attachments:
                    call = self._skid.call_with_files(
                        send, WireManagedReceipt, request.brief, request.attachments
                    )
                else:
                    call = self._skid.call(
                        send if first_send else [*command, "--observe"],
                        WireManagedReceipt,
                        text=request.brief if first_send else None,
                        write=first_send,
                    )
                receipt = await _until_stopped(call, cancellation)
            except AgentOutcomeUnknown:
                receipt = WireFailure(code="unavailable", dispatch="unknown")
            if receipt is None:
                return
            if (
                isinstance(receipt, WireManagedReceipt)
                and receipt.actionId == stored.id
                and receipt.target.session.machine == machine_id
                and receipt.target.ref == terminal.terminal
                and receipt.target.conversation == conversation
                and (epoch is None or receipt.epoch == epoch)
                and (actor is None or receipt.target == actor)
            ):
                if (
                    receipt.state in {"accepted", "steered"}
                    and receipt.actualRoot
                    and receipt.acceptedItem
                    and (request.mode == "direct" or receipt.state == "accepted")
                ):
                    await self._actions.confirm_managed_input(receipt)
                    root = receipt.actualRoot
                    break
                if receipt.state in {
                    "refused",
                    "failed",
                    "interrupted",
                    "invalid",
                    "conflict",
                }:
                    await finish(
                        JobOutcome(
                            state="interrupted"
                            if receipt.state == "interrupted"
                            else "failed",
                            reason=(
                                "input_refused"
                                if receipt.state == "refused"
                                else receipt.reason or receipt.state
                            ),
                        )
                    )
                    return
            elif (
                first_send
                and isinstance(receipt, WireFailure)
                and receipt.dispatch == "not_sent"
            ):
                await finish(JobOutcome(state="failed", reason=receipt.code))
                return
            first_send = False
            await _until_stopped(asyncio.sleep(delay), cancellation)
            delay = min(delay * 2, 30.0)
        delay = 1.0
        while not cancellation.cancelled and root is not None:
            result = await _until_stopped(
                self._skid.call(
                    ["result", *address], WireManagedResult, deadline_seconds=305
                ),
                cancellation,
            )
            if result is None:
                return
            if isinstance(result, WireFailure):
                if result.code in {
                    "JobAcknowledged",
                    "JobNotFound",
                    "ReviewNotFound",
                }:
                    await finish(JobOutcome(state="unknown", reason="result_lost"))
                    return
                if result.code in {"JobConflict", "result_invalid"}:
                    await finish(
                        JobOutcome(state="unknown", reason="result_unverifiable")
                    )
                    return
            elif result.actionId == stored.id and result.actualRoot == root:
                if result.matches(result.answer):
                    seal = ManagedResultSeal.model_validate(
                        result.model_dump(exclude={"answer"})
                    )
                    await finish(
                        JobOutcome(
                            state=result.state,
                            reason=result.reason,
                            answer=result.answer or None,
                        ),
                        seal,
                    )
                    await self._ack_result(address, seal, result.answer, cancellation)
                    return
            await _until_stopped(asyncio.sleep(delay), cancellation)
            delay = min(delay * 2, 30.0)

    async def _observe_native(
        self,
        stored: StoredAction,
        request: AgentDelegateInput,
        submit: bool,
        cursor: int,
        cancellation: CancellationToken,
        on_event: Callable[[], None],
    ) -> None:
        from jarvis.agent_control import AgentOutcomeUnknown

        placement = stored.agent_placement
        job_id = str(stored.id)
        launch_id = UUID(
            bytes=hashlib.sha256(
                ("skid workflow native assignment\0" + job_id).encode()
            ).digest()[:16]
        )

        async def finish(outcome: JobOutcome) -> None:
            await self._actions.finish_delegation(
                stored.id,
                outcome,
                terminal=None,
                acknowledge=False,
                source_conversation_id=self._scope,
            )
            on_event()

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
                receipt.launchId != scoped_launch
                or receipt.machine != placement.machine_id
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
                        observed.launchId != scoped_launch
                        or observed.machine != placement.machine_id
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
                    seal = NativeResultSeal.model_validate(
                        value.model_dump(exclude={"answer"})
                    )
                    if await self._actions.finish_delegation(
                        stored.id,
                        JobOutcome(
                            state=value.state,
                            reason=value.reason,
                            answer=value.answer or None,
                        ),
                        terminal=terminal,
                        acknowledge=True,
                        source_conversation_id=self._scope,
                        native_result=seal,
                        after_attention=cursor,
                    ):
                        on_event()
                        await self._ack_result(
                            [job_id, "--machine-id", placement.machine_id],
                            seal,
                            value.answer,
                            cancellation,
                        )
                    return
                if observed.code == "native_protocol_invalid":
                    await finish(JobOutcome(state="unknown", reason=observed.code))
                    return
            await _until_stopped(asyncio.sleep(delay), cancellation)
            delay = min(delay * 2, 30.0)

    async def _launch_terminal(
        self,
        placement: AgentPlacement,
        launch_id: UUID,
        flags: list[str],
        submit: bool,
        cancellation: CancellationToken,
    ) -> JobTerminal | WireFailure | None:
        from jarvis.agent_control import AgentOutcomeUnknown

        scoped_launch = placement.observe_operation(launch_id)
        if placement.lifecycle is None:
            submit = False
        launch = ["start", "--machine-id", placement.machine_id, "--id", scoped_launch]
        delay = 1.0
        while not cancellation.cancelled:
            try:
                receipt = await _until_stopped(
                    self._skid.call(
                        [*launch, "--interface", "managed", *flags]
                        if submit
                        else [*launch, "--observe"],
                        WireManagedLaunch,
                        write=submit,
                    ),
                    cancellation,
                )
            except AgentOutcomeUnknown:
                receipt = WireFailure(code="unavailable", dispatch="unknown")
            if receipt is None:
                return None
            if isinstance(receipt, WireFailure):
                if submit and receipt.dispatch == "not_sent":
                    return receipt
                if (
                    placement.lifecycle is None
                    and receipt.code == "OperationUnobserved"
                ):
                    return WireFailure(
                        code="original_launch_scope_unavailable", dispatch="unknown"
                    )
            elif (
                receipt.interface == "managed"
                and receipt.launchId == scoped_launch
                and receipt.machine == placement.machine_id
            ):
                if receipt.state == "refused":
                    code = (
                        "additional_directory_trust_required"
                        if receipt.reason == "additional_directory_trust_required"
                        else "launch_refused"
                    )
                    return WireFailure(code=code, dispatch="not_sent")
                if (
                    receipt.ref is not None
                    and receipt.handle is not None
                    and receipt.admissionFailure is None
                ):
                    return JobTerminal(
                        terminal=receipt.ref,
                        handle=receipt.terminal_handle(),
                        live=receipt.handle,
                    )
            submit = False
            await _until_stopped(asyncio.sleep(delay), cancellation)
            delay = min(delay * 2, 30.0)
        return None

    async def _managed_view(
        self,
        machine_id: AgentMachineId,
        terminal: JobTerminal,
        cancellation: CancellationToken,
    ) -> WireManagedView | WireFailure | None:
        delay = 1.0
        while not cancellation.cancelled:
            observed = await _until_stopped(
                self._skid.call(
                    ["info", "--ref", terminal.live or terminal.terminal],
                    ObservedSession,
                ),
                cancellation,
            )
            if observed is None:
                return None
            if isinstance(observed, WireFailure) and observed.code in {
                "SessionIdentityMismatch",
                "SessionNotFound",
            }:
                return WireFailure(code="conversation_unavailable", dispatch="not_sent")
            if (
                not isinstance(observed, WireFailure)
                and observed.machine == machine_id
                and observed.session.ref == terminal.terminal
                and observed.managed is not None
            ):
                if not observed.matches_managed_actor():
                    return WireFailure(
                        code="managed_actor_changed", dispatch="not_sent"
                    )
                if "managed-session/3" not in observed.managed.capabilities:
                    return WireFailure(
                        code="ManagedSessionProtocolMismatch", dispatch="not_sent"
                    )
                return observed.managed
            await _until_stopped(asyncio.sleep(delay), cancellation)
            delay = min(delay * 2, 30.0)
        return None

    async def _ack_result(
        self,
        address: list[str],
        seal: ManagedResultSeal,
        answer: str,
        cancellation: CancellationToken,
    ) -> None:
        request = json.dumps(
            {**seal.model_dump(mode="json", exclude_none=True), "answer": answer},
            ensure_ascii=False,
        )
        delay = 1.0
        while not cancellation.cancelled:
            observed = await _until_stopped(
                self._skid.call(
                    ["ack", *address, "--stdin"],
                    WireManagedAck,
                    text=request,
                    deadline_seconds=305,
                ),
                cancellation,
            )
            if (
                isinstance(observed, WireManagedAck)
                and observed.actionId == seal.actionId
            ):
                await self._actions.acknowledge_delegation(seal.actionId)
                return
            await _until_stopped(asyncio.sleep(delay), cancellation)
            delay = min(delay * 2, 30.0)
