"""Recover each assignment from its launch key and the ordered skid ledger."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from contextlib import suppress
from typing import TYPE_CHECKING, Any
from uuid import UUID

import httpx
from llm_agent_kernel import CancellationToken
from llm_tools.content import utf8_slice

from jarvis.agent_tools import (
    AgentDelegateInput,
    AgentDelegateReceipt,
    AgentTarget,
    JobOutcome,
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

        running: dict[UUID, CancellationToken] = {}

        async def observe(stored: StoredAction, stop: CancellationToken) -> None:
            outcome = await _until_stopped(self._observe(stored, stop), cancellation)
            if outcome is not None:
                await self._actions.finish_delegation(
                    stored.id, outcome, source_conversation_id=self._scope
                )
                on_event()

        async with asyncio.TaskGroup() as group:
            while not cancellation.cancelled:
                self._changed.clear()
                stopping = await paused()
                # A job can finish while the query is in flight. Retire its token
                # only when the database no longer lists it.
                previous, running = running, {}
                for stored, stopped in await self._actions.active_delegations(
                    source_conversation_id=self._scope
                ):
                    stop = previous.get(stored.id)
                    if stop is None:
                        require_current_action_binding(stored, plan)
                        stop = CancellationToken()
                        group.create_task(observe(stored, stop))
                    running[stored.id] = stop
                    if stopping or stopped:
                        stop.cancel()
                await _until_stopped(self._changed.wait(), cancellation)

    async def _observe(
        self, stored: StoredAction, stop: CancellationToken
    ) -> JobOutcome:
        while True:
            try:
                return await self._turn(stored, stop)
            except httpx.HTTPError:
                # A lost response, including StartSession, leaves the key authoritative.
                await asyncio.sleep(2)

    async def _session(self, key: str) -> dict[str, Any] | None:
        try:
            return (await self._skid.call("GetSession", clientLaunchKey=key))["session"]
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 404:
                raise
            return None

    async def _turn(self, stored: StoredAction, stop: CancellationToken) -> JobOutcome:
        async def check_stop() -> bool:
            if not stop.cancelled and not await self._actions.delegation_can_launch(
                stored, source_conversation_id=self._scope
            ):
                stop.cancel()
            return stop.cancelled

        key = str(stored.id)
        session = await self._session(key)
        if session is None:
            if await check_stop():
                return JobOutcome(state="interrupted", reason="owner_stopped")
            request = AgentDelegateInput.model_validate(stored.payload)
            try:
                launched = await self._skid.call(
                    "StartSession",
                    clientLaunchKey=key,
                    hostId=request.host_id,
                    profileKey=request.profile_key,
                    cwd=request.cwd,
                    initialPrompt=request.brief,
                    model=request.model,
                    effort=request.effort,
                )
                session = launched["session"]
            except httpx.HTTPStatusError as exc:
                # A provider refusal can follow durable creation.
                session = await self._session(key)
                if session is None:
                    return JobOutcome(
                        state="failed", reason=exc.response.json()["code"]
                    )

        session_id = session["sessionId"]
        after = "0"
        blocks: list[str] = []
        failed = False
        open_ids: set[str] = set()

        async def drain() -> JobOutcome | None:
            nonlocal after, failed
            while True:
                page = await self._skid.call(
                    "GetEvents", sessionId=session_id, afterSeq=after
                )
                for event in page.get("events", ()):
                    # seq is a decimal string. Ledger order freezes the prefix at
                    # the first root completion, even across pages or a restart.
                    after = event["seq"]
                    if event.get("scopeId"):
                        continue
                    if "error" in event:
                        failed = True
                    elif "interactionOpened" in event:
                        open_ids.add(event["interactionOpened"]["providerRequestId"])
                    elif "interactionResolved" in event:
                        open_ids.discard(
                            event["interactionResolved"]["providerRequestId"]
                        )
                    elif "turnLifecycle" in event and not event["turnLifecycle"].get(
                        "started"
                    ):
                        if failed:
                            return JobOutcome(state="failed", reason="turn_failed")
                        return JobOutcome(
                            state="answered",
                            answer="".join(blocks).replace("\x00", "\ufffd"),
                        )
                    elif (
                        event.get("message", {}).get("role") == "MESSAGE_ROLE_ASSISTANT"
                    ):
                        blocks.append(event["message"].get("text", ""))
                if not page.get("hasMore"):
                    return None

        while (outcome := await drain()) is None:
            if session["phase"] in (
                "SESSION_PHASE_CLOSING",
                "SESSION_PHASE_ENDED",
                "SESSION_PHASE_FAILED",
            ):
                # Session exit clears pending rows without resolving ledger events.
                if open_ids:
                    return JobOutcome(state="failed", reason="interaction_unsupported")
                return JobOutcome(state="interrupted", reason="session_ended")
            if await check_stop():
                with suppress(httpx.HTTPError):
                    await self._skid.call(
                        "CancelTurn",
                        sessionId=session_id,
                        turnId=session.get("activeTurnId", ""),
                    )
                break
            if session.get("pendingInteractions"):
                break
            await asyncio.sleep(1)
            session = (await self._skid.call("GetSession", clientLaunchKey=key))[
                "session"
            ]

        await self._skid.call("CloseSession", sessionId=session_id)
        # Completion may have beaten the close fence.
        if outcome is None:
            outcome = await drain()
        if outcome is not None:
            return outcome
        if open_ids:
            return JobOutcome(state="failed", reason="interaction_unsupported")
        return JobOutcome(
            state="interrupted",
            reason="owner_stopped" if stop.cancelled else "session_ended",
        )
