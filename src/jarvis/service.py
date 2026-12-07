"""Bounded Jarvis host-service composition."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from time import perf_counter
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

from llm_agent_kernel import CancellationToken
from llm_tools import FrozenToolPlan

from jarvis.attachments import AttachmentStore, WebUpload
from jarvis.delegation import Delegations
from jarvis.event_polling import EventPoller
from jarvis.fcm import FcmSender
from jarvis.home_notices import deliver_pending
from jarvis.memory_service import MemoryService
from jarvis.messages import IngressUnavailable, MessageStore, OwnerControl
from jarvis.native_runtime import NativeRunOutcome
from jarvis.ownership import OwnedDatabase
from jarvis.phone import PhoneSlot
from jarvis.presence import Presence
from jarvis.proactivity import WorkWakeTimer
from jarvis.settings import Settings
from jarvis.state import PausedState
from jarvis.workspace_blocks import retire_workspace_retries

if TYPE_CHECKING:
    from jarvis.workspace_consent import WorkspaceApprovals
    from jarvis.workspace_host import WorkspaceHost

LOGGER = logging.getLogger(__name__)


class NativeRunnerPort(Protocol):
    notify_delivery: Callable[[], None]
    notify_work: Callable[[], None]

    async def run(self, cancellation: CancellationToken) -> NativeRunOutcome: ...
    async def recover_memory(self) -> None: ...
    async def close(self) -> None: ...


type BackgroundWork = Callable[[CancellationToken], Awaitable[bool]]


class ActionRecoveryPort(Protocol):
    async def recover(self, *, allow_queued_execution: bool = True) -> int: ...

    @property
    def retry_at(self) -> datetime | None: ...

    @property
    def home_retry_at(self) -> datetime | None: ...


class JarvisService:
    """Coordinate owner submissions, background work and notification delivery."""

    def __init__(
        self,
        *,
        settings: Settings,
        database: OwnedDatabase,
        paused: PausedState,
        delivery: FcmSender,
        phone: PhoneSlot,
        runner: NativeRunnerPort,
        background: BackgroundWork,
        dreamer: BackgroundWork,
        action_plan: FrozenToolPlan,
        action_recovery: ActionRecoveryPort,
        delegations: Delegations,
        dispatch_lane: asyncio.Lock,
        memory: MemoryService,
        work_timer: WorkWakeTimer,
        event_poller: EventPoller,
        attachments: AttachmentStore,
        presence: Presence,
        workspace: WorkspaceHost,
        workspace_approvals: WorkspaceApprovals | None = None,
        dispatch_workspace_approval: Callable[[], Awaitable[bool]] | None = None,
        dream_sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        memory_due: Callable[[], Awaitable[datetime | None]] | None = None,
    ) -> None:
        self._settings = settings
        self._attachments = attachments
        self.presence = presence
        self._memory = memory
        self._work_timer = work_timer
        self._event_poller = event_poller
        self._database = database
        self._store = MessageStore(database)
        self._workspace_enrollment = workspace.enrollment
        self._workspace_approvals = workspace_approvals
        self._dispatch_workspace_approval = dispatch_workspace_approval
        if workspace_approvals is not None:
            workspace_approvals.notify_work = self.request_work
            workspace_approvals.notify_delivery = self.request_delivery
        self._paused = paused
        self._delivery = delivery
        self._phone = phone
        self._runner = runner
        self._background = background
        self._memory_due = memory_due
        self._dreamer = dreamer
        self._action_plan = action_plan
        self._action_recovery = action_recovery
        self._delegations = delegations
        self._dream_sleep = dream_sleep
        self._work = asyncio.Event()
        self._native_wake: asyncio.TimerHandle | None = None
        self._shutdown = asyncio.Event()
        self._dispatch_lane = dispatch_lane
        self._delivery_work = asyncio.Event()
        self._runner.notify_delivery = self.request_delivery
        self._runner.notify_work = self.request_work
        self._active_lock = asyncio.Lock()
        self._active_cancellation: CancellationToken | None = None
        self._background_cancellation: CancellationToken | None = None
        self._delegation_cancellation = CancellationToken()
        self._dream_due = False
        self._startup_ready = False

    async def startup(self) -> None:
        await self._attachments.clean_spool()
        await self._runner.recover_memory()
        await retire_workspace_retries(
            self._database, self._settings.owner_scope, self._workspace_enrollment
        )
        if self._workspace_approvals is not None:
            await self._workspace_approvals.recover()
        self._startup_ready = True
        self._event_poller.notify_changed()
        self._work.set()

    async def submit(
        self,
        submission_id: UUID,
        text: str,
        uploads: tuple[WebUpload, ...],
        *,
        control: OwnerControl | None = None,
    ) -> tuple[UUID, bool]:
        async with self._active_lock:
            if not self.events_publication_allowed():
                raise IngressUnavailable("jarvis is offline")
            result = await self._store.submit(
                submission_id,
                text,
                uploads,
                control=control,
                scope=self._settings.owner_scope,
                spool=self._settings.runtime_state_directory / "uploads",
            )
            if not result.inserted:
                return result.message.id, False
            if result.message.control_kind == "pause":
                if self._active_cancellation is not None:
                    self._active_cancellation.cancel()
        self.request_work()
        self.request_delivery()
        self._delegations.notify_changed()
        self._work_timer.notify_changed()
        self._event_poller.notify_changed()
        return result.message.id, True

    def events_publication_allowed(self) -> bool:
        return self._startup_ready and not self._shutdown.is_set()

    async def run_worker(self) -> None:
        """Run until shutdown, draining serial work and pending delivery."""

        self._work_timer.notify_changed()
        timer = asyncio.create_task(self._work_timer.run(), name="jarvis-work-timer")
        poller = asyncio.create_task(
            self._event_poller.run(self._shutdown), name="jarvis-event-poller"
        )
        delivery = asyncio.create_task(self._deliver(), name="jarvis-delivery")
        self.request_delivery()
        dream = asyncio.create_task(self._dream_timer(), name="jarvis-dream-timer")
        delegation = asyncio.create_task(
            self._delegations.run(
                self._delegation_cancellation,
                paused=self._paused.is_paused,
                plan=self._action_plan,
                on_event=self.request_work,
            ),
            name="jarvis-delegations",
        )
        tasks = (poller, timer, delegation, delivery, dream)
        stopped: asyncio.Task[None] | None = None

        def child_stopped(task: asyncio.Task[None]) -> None:
            nonlocal stopped
            if not self._shutdown.is_set():
                stopped = task
                self.request_shutdown()

        for task in tasks:
            task.add_done_callback(child_stopped)
        try:
            while not self._shutdown.is_set():
                await self._work.wait()
                self._work.clear()
                if self._shutdown.is_set():
                    return
                self._set_native_wake(None)
                await self._drain()
        finally:
            self.request_shutdown()
            self._database.cancel_between_transactions(timer, delivery, dream)
            results = await asyncio.gather(*tasks, return_exceptions=True)
            try:
                await self._runner.close()
                for result in results:
                    if isinstance(result, Exception):
                        raise result
            finally:
                if stopped is not None:
                    if not stopped.cancelled():
                        stopped.result()
                    raise RuntimeError(f"{stopped.get_name()} stopped unexpectedly")

    def request_work(self) -> None:
        if self._background_cancellation is not None:
            self._background_cancellation.cancel()
        self._work.set()

    def _set_native_wake(self, deadline: datetime | None) -> None:
        if self._native_wake is not None:
            self._native_wake.cancel()
            self._native_wake = None
        if deadline is not None and not self._shutdown.is_set():
            delay = max(0.0, (deadline - datetime.now(UTC)).total_seconds())
            self._native_wake = asyncio.get_running_loop().call_later(
                delay, self.request_work
            )

    def request_shutdown(self) -> None:
        self._shutdown.set()
        self._set_native_wake(None)
        self._event_poller.notify_changed()
        self._work.set()
        if self._active_cancellation is not None:
            self._active_cancellation.cancel()
        if self._background_cancellation is not None:
            self._background_cancellation.cancel()
        self._delegation_cancellation.cancel()

    def request_delivery(self) -> None:
        self._delivery_work.set()

    async def _deliver(self) -> None:
        backoff = 2.0
        while not self._shutdown.is_set():
            await self._delivery_work.wait()
            self._delivery_work.clear()
            failure = await deliver_pending(
                self._database,
                self._delivery,
                self._phone,
                self._settings.delivery_batch_size,
            )
            if failure is None:
                backoff = 2.0
                continue
            delay = (
                max(backoff, failure.retry_after)
                if failure.kind == "temporary"
                else 60.0
            )
            LOGGER.warning(
                "notification pending: kind=%s status=%s retry_in=%ss",
                failure.kind,
                failure.status,
                delay,
            )
            if failure.kind == "temporary":
                backoff = min(backoff * 2, 300)
                await asyncio.sleep(delay)
            else:
                try:
                    await asyncio.wait_for(self._delivery_work.wait(), timeout=delay)
                except TimeoutError:
                    pass
            self.request_delivery()

    async def _drain(self) -> None:
        if not self._startup_ready:
            return
        while not self._shutdown.is_set():
            foreground_started = perf_counter()
            inactive = await self._paused.is_paused()
            recovered = await self._recover_actions(allow_queued_execution=not inactive)
            if inactive:
                self._set_native_wake(self._action_recovery.home_retry_at)
                await self._memory.publish()
                return
            if recovered:
                LOGGER.info(
                    "foreground action recovery: elapsed_ms=%.3f",
                    (perf_counter() - foreground_started) * 1000,
                )
                continue
            cancellation = CancellationToken()
            async with self._active_lock:
                if self._shutdown.is_set():
                    return
                self._active_cancellation = cancellation
            try:
                outcome = await self._runner.run(cancellation)
                self.presence.deferral = outcome.deferral
            finally:
                async with self._active_lock:
                    self._active_cancellation = None
                    self.presence.clear_attempt()
            self.request_delivery()
            LOGGER.info(
                "native main completed: status=%s elapsed_ms=%.3f",
                outcome.status,
                (perf_counter() - foreground_started) * 1000,
            )
            if outcome.status == "stopped":
                return
            if outcome.status not in {"no_work", "blocked"}:
                continue
            if self._work.is_set():
                return
            retry_at = await self._store.next_native_retry_at(
                source_conversation_id=self._settings.owner_scope
            )
            dreamed = False
            if self._dream_due:
                dreamed = await self._run_background_once(self._dreamer)
                self._dream_due = False
            progressed = dreamed or await self._run_background_once(self._background)
            if not progressed or outcome.status == "blocked":
                deadlines = [retry_at, outcome.retry_at, self._action_recovery.retry_at]
                if self._memory_due is not None:
                    # The separate memory server can finish a vector or admit a source
                    # without a native conversation waking this service.
                    now = datetime.now(UTC)
                    due = await self._memory_due()
                    deadlines.append(
                        min(
                            now + timedelta(minutes=1),
                            max(now + timedelta(seconds=1), due)
                            if due is not None
                            else now + timedelta(minutes=1),
                        )
                    )
                self._set_native_wake(
                    min((d for d in deadlines if d is not None), default=None)
                )
                return

    async def _recover_actions(self, *, allow_queued_execution: bool) -> int:
        if self._dispatch_lane.locked():
            return 0
        async with self._dispatch_lane:
            recovered_actions = await self._action_recovery.recover(
                allow_queued_execution=allow_queued_execution
            )
            approval_ran = (
                allow_queued_execution
                and self._dispatch_workspace_approval is not None
                and await self._dispatch_workspace_approval()
            )
        if recovered_actions:
            LOGGER.warning(
                "Recovered interrupted actions: count=%d",
                recovered_actions,
            )
            self.request_delivery()
        return recovered_actions + int(approval_ran)

    async def _run_background_once(self, worker: BackgroundWork) -> bool:
        if self._work.is_set() or self._shutdown.is_set():
            return False
        cancellation = CancellationToken()
        async with self._active_lock:
            self._background_cancellation = cancellation
            if self._work.is_set():
                cancellation.cancel()
        try:
            started = perf_counter()
            progressed = await worker(cancellation)
            LOGGER.info(
                "memory idle opportunity: worker=%s elapsed_ms=%.3f "
                "progressed=%s interrupted=%s",
                "dreamer" if worker is self._dreamer else "compactor",
                (perf_counter() - started) * 1000,
                progressed,
                cancellation.cancelled,
            )
            return progressed
        finally:
            async with self._active_lock:
                if self._background_cancellation is cancellation:
                    self._background_cancellation = None

    async def _dream_timer(self) -> None:
        while not self._shutdown.is_set():
            self._dream_due = True
            self._work.set()
            await self._dream_sleep(60)
