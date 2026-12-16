"""One main native turn; canonical requests and existing receipts survive sessions."""

from __future__ import annotations

import asyncio
import fcntl
import logging
import os
from collections import Counter
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal, Protocol, cast
from uuid import UUID, uuid4

from llm_agent_kernel import (
    CancellationToken,
    Checkpoint,
    HostInput,
    HostRef,
    InputId,
    NativeDefect,
    NativeDefinition,
    NativeDispatchLineage,
    NativeRequest,
    NativeRequestFit,
    NativeSubmissionConflict,
    NativeUncertain,
    NoNewInput,
    Preempt,
    ProviderSessionLease,
    input_batch,
    native_request_fit,
    run_native,
)
from llm_tools import (
    InvocationPosition,
    ParsedJson,
    PromptAttribute,
    PromptAttributeName,
    PromptJson,
    PromptSection,
    PromptSectionKind,
    PromptSections,
    ReplayPolicy,
    raw_input_digest,
)
from provider_runtime.agent_runtime import (
    AgentMessage,
    AgentNotSubmitted,
    AgentRuntimeError,
    AgentSubmissionRejected,
    AgentTerminal,
    AgentToolUse,
    NativeTerminalEvidence,
    OutputSchemaMismatch,
)
from sqlalchemy import case, exists, func, literal, or_, select, true, update
from sqlalchemy import text as sql_text

from jarvis._thread_io import joined_thread
from jarvis.actions import ActionStore, retired_worker_predicate
from jarvis.admission import AdmissionClosed, ExactToolBudgetFactory, JarvisOwner
from jarvis.antigravity_personal import (
    ACP_REQUEST_SCHEMA,
    Permissions,
    recover_interactive,
    run_owner_chat,
)
from jarvis.codex_config import NATIVE_ROUTES, NativeRoute
from jarvis.db import (
    action,
    active_native_attempt,
    agy_chat_turn,
    message,
    native_attempt,
    native_input_delivery,
    native_invocation,
    proven_native_delivery,
    read_position,
)
from jarvis.definitions import RoleDefinitions, with_main_provider
from jarvis.input_framing import home_context, host_input
from jarvis.kernel import DeferredRoute, KernelRuntime, RouteSelector, SelectedRoute
from jarvis.memory_contract import MEMORY_SAVE_NOTE_SPEC, MemoryError, render_ready_view
from jarvis.memory_service import MemoryService
from jarvis.messages import (
    MessageStore,
    StoredMessage,
    causal_component_ids,
    latest_control,
    live_waking_input,
    waking_input_identity,
)
from jarvis.native_diagnostics import log_native_failure
from jarvis.native_journal import (
    NEON_REFILL_INTERVAL,
    NeonOpeningUnavailable,
    PostgresNativeJournal,
    recover_sealed_turn,
)
from jarvis.native_protocol import FINAL_CONTENT_REJECTED, render_terminal
from jarvis.native_publication import NativeContentDefect, publish_progress
from jarvis.native_settlement import (
    ProductSettlement,
    StaleNativeProduct,
    commit_product,
    consume_fenced_losses,
    defer_first_sample_refusal,
    fail_native_product,
    native_loss_product,
    never_submitted,
    park_unadmitted_input,
)
from jarvis.ownership import (
    DeploymentOwnershipDefect,
    lock_conversation,
)
from jarvis.read_positions import PostgresReadRecorder
from jarvis.receipt_tools import original_read_position, receipt_scope
from jarvis.stock_observations import StockObservationWriter
from jarvis.tool_results import completed_tool_result, memory_view_section
from jarvis.workspace_host import WorkspaceHost

if TYPE_CHECKING:
    from provider_runtime.agent_runtime.neon_control import NeonControl
    from sqlalchemy import RowMapping
    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

    from jarvis.presence import Presence
    from jarvis.write_dispatch import WriteToolDispatcher

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class NativeRunOutcome:
    status: Literal["no_work", "progressed", "blocked", "stopped"]
    retry_at: datetime | None = None
    deferral: DeferredRoute | None = None


async def opening_memory_prefix(
    memory: MemoryService,
) -> tuple[int | None, PromptSections]:
    view = await memory.turn_view()
    if view is None:
        return None, PromptSections((memory_view_section("memory-unavailable"),))
    return view.admitted_through, PromptSections(
        (memory_view_section(render_ready_view(view)),)
    )


async def fit_native_input(
    owner: JarvisOwner,
    store: MessageStore,
    definition: NativeDefinition,
    event: StoredMessage,
    as_of: datetime,
    *,
    prefix: PromptSections,
    connection: AsyncConnection,
) -> tuple[HostInput, PromptSections, NativeRequestFit]:
    item = host_input(event)
    waiting = await store.waiting_input_count(owner.scope_id, connection=connection)
    receipts = await native_receipt_context(
        owner, input_ids=(item.input_id,), connection=connection
    )
    context = PromptSection(
        PromptSectionKind("request_context"),
        (PromptAttribute(PromptAttributeName("omitted_waiting_inputs"), str(waiting)),),
        None,
    )
    framed = HostInput(
        item.input_id,
        PromptSections((context, *receipts.sections, *item.sections.sections)),
        item.source_timestamp,
    )
    current = input_batch(
        (framed,), as_of, render_source_timestamps=True, render_batch_as_of=True
    )
    projected = PromptSections((*prefix.sections, current))
    return (
        framed,
        projected,
        native_request_fit(definition, projected, operation="start"),
    )


class NativeInputs:
    def __init__(
        self,
        *,
        owner: JarvisOwner,
        store: MessageStore,
        memory_cutoff: int | None,
        cancellation: CancellationToken,
    ) -> None:
        self.owner, self.store = owner, store
        self.memory_cutoff, self.cancellation = memory_cutoff, cancellation

    async def poll(self, request: NativeRequest, through_checkpoint: Checkpoint | None):
        del through_checkpoint
        if self.cancellation.cancelled:
            return Preempt("owner_stop")
        fenced = exists().where(
            native_attempt.c.id == UUID(request.attempt_id),
            or_(
                native_attempt.c.owner_epoch != str(self.owner.token),
                native_attempt.c.fenced_at.is_not(None),
            ),
        )
        async with self.owner.database.connect() as connection:
            control, stale = (
                await connection.execute(
                    select(
                        latest_control(self.owner.scope_id).scalar_subquery(), fenced
                    )
                )
            ).one()
        if control == "pause":
            return Preempt("owner_stop")
        if stale:
            return Preempt("owner_fenced")
        return NoNewInput()

    async def require_live_request(
        self, lineage: NativeDispatchLineage, request_ref: UUID
    ) -> bool:
        if str(request_ref) not in lineage.input_ids:
            raise NativeDefect("write request_ref is outside delivered live inputs")
        async with self.owner.database.connect() as connection:
            row = (
                await connection.execute(
                    select(
                        live_waking_input,
                        message.c.role,
                        latest_control(self.owner.scope_id)
                        .correlate(None)
                        .scalar_subquery()
                        .label("control"),
                    ).where(
                        message.c.id == request_ref,
                        message.c.source_conversation_id == self.owner.scope_id,
                        waking_input_identity,
                    )
                )
            ).one_or_none()
        if row is None:
            raise NativeDefect("write request_ref is outside delivered live inputs")
        await self.owner.require_current(lineage.permit)
        if row.control == "pause" or self.cancellation.cancelled:
            raise AdmissionClosed("new writes cannot enter after stop")
        if not row.live_waking_input:
            raise NativeDefect("write request_ref is outside delivered live inputs")
        return row.role == "owner"


class RecoverAction(Protocol):
    async def __call__(
        self, action_id: UUID, *, allow_queued_execution: bool
    ) -> None: ...


@asynccontextmanager
async def foreground_turn(fd: int, route: NativeRoute) -> AsyncIterator[None]:
    if route != "personal":
        yield
        return
    try:
        await joined_thread(fcntl.flock, fd, fcntl.LOCK_EX)
        # Even a rejected turn must wake the compactor's IN_MODIFY watch.
        os.pwrite(fd, b"1", 0)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)


class NativeRunner:
    def __init__(
        self,
        *,
        store: MessageStore,
        opening_reads: AsyncEngine,
        busy_fd: int,
        owner: JarvisOwner,
        kernel_runtime: KernelRuntime,
        route_selector: RouteSelector,
        definitions: RoleDefinitions,
        memory: MemoryService,
        dispatcher_factory: Callable[
            [NativeInputs, PostgresNativeJournal], WriteToolDispatcher
        ],
        actions: ActionStore,
        presence: Presence,
        workspace: WorkspaceHost | None = None,
        recover_action: RecoverAction | None = None,
        neon_control: NeonControl | None = None,
    ) -> None:
        self.store, self.owner = store, owner
        self.opening_reads = opening_reads
        self._busy_fd = busy_fd
        self.kernel, self.definitions = kernel_runtime, definitions
        self.route_selector = route_selector
        self.memory, self.actions = memory, actions
        self.presence = presence
        self.recover_action, self.neon_control = recover_action, neon_control
        self.workspace = workspace
        self.dispatcher_factory = dispatcher_factory
        self._session: ProviderSessionLease | None = None
        self._journal: PostgresNativeJournal | None = None
        self._dispatchers: list[WriteToolDispatcher] = []
        self._note_recovery_cursor: str | None = None
        self.permissions = Permissions(owner)
        self._owner_present_until = 0.0
        self.notify_delivery: Callable[[], None] = lambda: None
        self.notify_work: Callable[[], None] = lambda: None

    def owner_attached(self) -> bool:
        return asyncio.get_running_loop().time() < self._owner_present_until

    async def observe_owner(self) -> None:
        self._owner_present_until = asyncio.get_running_loop().time() + 8.0
        async with self.owner.database.connect() as connection:
            queued = await connection.scalar(
                select(agy_chat_turn.c.app_turn_id)
                .where(
                    agy_chat_turn.c.conversation_id == self.owner.scope_id,
                    agy_chat_turn.c.state == "queued",
                )
                .limit(1)
            )
        if queued is not None:
            self.notify_work()

    def track_dispatcher(self, dispatcher: WriteToolDispatcher) -> None:
        self._dispatchers.append(dispatcher)

    async def record(self, attempt_id: str, message: AgentMessage) -> None:
        if self._journal is None:
            raise NativeDefect("public message has no active native journal")
        await publish_progress(self.owner, attempt_id, message, self.workspace)
        await self.memory.publish()

    async def recover_memory(self) -> None:
        self._note_recovery_cursor = await _recover_native_note_saves(
            self.owner, self.memory, self._note_recovery_cursor
        )
        await self.memory.publish()
        await self.memory.recover_stock_observations()
        self.notify_delivery()

    async def run(self, cancellation: CancellationToken) -> NativeRunOutcome:
        self._dispatchers = [item for item in self._dispatchers if item.check_effects()]
        route_selector = (
            None
            if cancellation.cancelled or await self.store.paused(self.owner.scope_id)
            else self.route_selector
        )
        await recover_interactive(self)
        await recover_native_products(
            self.owner,
            route_selector=route_selector,
            workspace=self.workspace,
            recover_action=self.recover_action,
        )
        await self.recover_memory()
        if cancellation.cancelled or await self.store.paused(self.owner.scope_id):
            return NativeRunOutcome("stopped")
        excluded: list[NativeRoute | None] = []
        retry_at: datetime | None = None
        first_deferral = None
        while True:
            pending = await self.store.next_pending_input(
                source_conversation_id=self.owner.scope_id,
                exclude_retry_routes=tuple(excluded),
            )
            if pending is None:
                if (
                    self.owner_attached()
                    and not cancellation.cancelled
                    and await run_owner_chat(self, cancellation)
                ):
                    return NativeRunOutcome("progressed")
                return NativeRunOutcome(
                    "blocked" if excluded else "no_work",
                    retry_at,
                    first_deferral,
                )
            await self.owner.require_current(
                self.owner.permit("jarvis-codex-admission")
            )
            if cancellation.cancelled or await self.store.paused(self.owner.scope_id):
                return NativeRunOutcome("stopped")
            pinned = _retry_pin(pending)
            selected = await self.route_selector.choose_route(pinned=pinned)
            if cancellation.cancelled or await self.store.paused(self.owner.scope_id):
                return NativeRunOutcome("stopped")
            if isinstance(selected, DeferredRoute):
                outcome = selected
            else:
                outcome = await self._run_selected(pending, selected, cancellation)
            if isinstance(outcome, NativeRunOutcome):
                if outcome.status != "blocked" or retry_at is None:
                    return outcome
                return NativeRunOutcome(
                    "blocked", min(retry_at, outcome.retry_at or retry_at)
                )
            if first_deferral is None:
                first_deferral = self.route_selector.describe_deferral(outcome, pinned)
            deadline = outcome.reset_at
            if deadline is not None and deadline > datetime.now(UTC):
                retry_at = deadline if retry_at is None else min(retry_at, deadline)
            excluded.append(pinned)

    async def _run_selected(
        self,
        pending: StoredMessage,
        selected: SelectedRoute,
        cancellation: CancellationToken,
    ) -> NativeRunOutcome | DeferredRoute:
        definition = with_main_provider(self.definitions.main, selected.provider)
        plan = self.definitions.plan
        cutoff, source = await opening_memory_prefix(self.memory)
        if cancellation.cancelled:
            return NativeRunOutcome("stopped")
        as_of = datetime.now(UTC)
        attempt_id = str(uuid4())
        permit = self.owner.permit("jarvis-native:" + attempt_id)
        async with self.opening_reads.begin() as connection:
            await connection.execute(
                sql_text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            )
            event, projected, fit = await fit_native_input(
                self.owner,
                self.store,
                definition,
                pending,
                as_of,
                prefix=source,
                connection=connection,
            )
        if fit.overflow is not None:
            actual, limit, unit = fit.overflow
            parked = await park_unadmitted_input(
                self.owner,
                pending.id,
                cancellation,
                f"the opening needed {actual} {unit}, limit {limit}",
            )
            if parked:
                self.notify_delivery()
            return NativeRunOutcome("progressed" if parked else "blocked")
        await self.owner.require_current(permit)
        if cancellation.cancelled or await self.store.paused(self.owner.scope_id):
            return NativeRunOutcome("stopped")
        request = NativeRequest(
            attempt_id,
            permit,
            "thread",
            (event.input_id,),
            projected,
            projected,
            plan,
            "restart_reasoning",
            None,
            Checkpoint(str(event.input_id)),
        )
        async with foreground_turn(self._busy_fd, selected.route):
            try:
                self._session = await self.kernel.provider.acquire_native(
                    definition, plan, permit, None
                )
            except (AgentRuntimeError, OSError) as error:
                self.route_selector.opening_failed(selected.route)
                LOGGER.warning(
                    "native opening blocked: route=%s type=%s",
                    selected.route,
                    type(error).__name__,
                )
                return DeferredRoute.opening_failure(selected.route)
            return await self._run_opened(
                selected, definition, request, cutoff, cancellation
            )

    async def _run_opened(
        self,
        selected: SelectedRoute,
        definition: NativeDefinition,
        request: NativeRequest,
        cutoff: int | None,
        cancellation: CancellationToken,
    ) -> NativeRunOutcome | DeferredRoute:
        session = self._session
        if session is None:
            raise NativeDefect("supervision requires an acquired native session")
        attempt_id = request.attempt_id
        plan = request.plan
        protocol_fault = False
        terminal = None
        native_inputs = None
        observations = None
        try:
            try:
                ref = session.session.ref
                if (ref.profile_key, ref.backend, ref.transport) != (
                    selected.route,
                    definition.provider.backend,
                    definition.provider.transport,
                ):
                    raise NativeDefect("acquired session changed the selected route")
                journal = PostgresNativeJournal(
                    self.owner.database,
                    definition=definition,
                    plan=plan,
                    owner=self.owner,
                    memory=self.memory,
                    neon_control=self.neon_control,
                    on_armed=self.presence.arm,
                )
                self._journal = journal
                native_inputs = NativeInputs(
                    owner=self.owner,
                    store=self.store,
                    memory_cutoff=cutoff,
                    cancellation=cancellation,
                )
                dispatcher = self.dispatcher_factory(native_inputs, journal)
                dispatcher.on_effect_settled = self.notify_work
                self._dispatchers.append(dispatcher)
                observations = StockObservationWriter(self.memory, UUID(attempt_id))

                def stock_tool(event: AgentToolUse) -> None:
                    self.presence.stock(event)
                    observations.offer(event)

                terminal = await run_native(
                    definition=definition,
                    request=request,
                    provider=self.kernel.provider,
                    session=session,
                    owner=self.owner,
                    journal=journal,
                    inputs=native_inputs,
                    dispatch=dispatcher,
                    budgets=ExactToolBudgetFactory(),
                    messages=self,
                    cancellation=cancellation,
                    on_stock_tool=stock_tool,
                )
            except DeploymentOwnershipDefect:
                raise
            except (NativeUncertain, NativeSubmissionConflict):
                terminal = None
            except NeonOpeningUnavailable:
                self.route_selector.opening_failed(selected.route)
                LOGGER.warning("paid native control unavailable before submission")
                return DeferredRoute.opening_failure(selected.route)
            except NativeDefect as error:
                log_native_failure(LOGGER, error, attempt_id=attempt_id, boundary="run")
                terminal = None
                protocol_fault = True
            if await self.store.paused(self.owner.scope_id):
                await recover_native_products(
                    self.owner,
                    workspace=self.workspace,
                    recover_action=self.recover_action,
                )
                return NativeRunOutcome("stopped")
            if cancellation.cancelled:
                return NativeRunOutcome("stopped")
            journal = self._journal
            refusal = None if journal is None else await journal.close_neon(attempt_id)
            if cancellation.cancelled:
                return NativeRunOutcome("stopped")
            if journal is not None and refusal is not None:
                session, self._session = self._session, None
                if session is not None:
                    await self.kernel.provider.discard(session)
                await journal.fence(attempt_id, "neon_first_sample_refused")
                deferred = await defer_first_sample_refusal(
                    self.owner, attempt_id, refusal
                )
                if deferred is not None:
                    # Recheck admission on the next pass. Personal may have reset.
                    return NativeRunOutcome("progressed")
            if (
                terminal is None
                or isinstance(terminal, AgentNotSubmitted | AgentSubmissionRejected)
                or not isinstance(terminal.evidence, NativeTerminalEvidence)
            ):
                result = await _settle_failed_opening(
                    self.owner,
                    request,
                    protocol_fault,
                    cancellation,
                    route_selector=self.route_selector,
                    workspace=self.workspace,
                    recover_action=self.recover_action,
                )
            else:
                try:
                    result = await _settle_native_product(
                        self.owner,
                        attempt_id,
                        workspace=self.workspace,
                        recover_action=self.recover_action,
                    )
                except Exception as error:
                    log_native_failure(
                        LOGGER, error, attempt_id=attempt_id, boundary="terminal"
                    )
                    raise
            progressed = result.status == "committed" or result.eligibility_changed
            return NativeRunOutcome("progressed" if progressed else "blocked")
        finally:
            journal, self._journal = self._journal, None
            session, self._session = self._session, None
            drain_deadline = (
                asyncio.get_running_loop().time()
                + definition.control.interrupt_grace_seconds
            )
            try:
                try:
                    if journal is not None:
                        await journal.close_neon(attempt_id)
                finally:
                    if session is not None:
                        await self.kernel.provider.discard(session)
                await self.memory.publish()
                self.notify_delivery()
            finally:
                if observations is not None:
                    complete = isinstance(
                        terminal, AgentNotSubmitted | AgentSubmissionRejected
                    ) or (
                        isinstance(terminal, AgentTerminal)
                        and isinstance(terminal.evidence, NativeTerminalEvidence)
                        and terminal.status == "succeeded"
                        and not cancellation.cancelled
                    )
                    await observations.close(drain_deadline, incomplete=not complete)

    async def close(self) -> None:
        for dispatcher in self._dispatchers:
            await dispatcher.close()
        if self._session is not None:
            await self.kernel.provider.discard(self._session)
            self._session = None


def _retry_pin(value: StoredMessage) -> NativeRoute | None:
    if value.native_retry_after is None:
        return None
    stored = value.trace.get("native_retry")
    if not isinstance(stored, dict):
        raise NativeDefect("a due retry has no prepared route evidence")
    retry = cast(dict[str, object], stored)
    route = retry.get("route")
    if not isinstance(retry.get("attempt_id"), str) or route not in NATIVE_ROUTES:
        raise NativeDefect("a due retry has no original route")
    match retry.get("selection"):
        case "fresh":
            return None
        case "pinned":
            return route
        case _:
            raise NativeDefect("a due retry has an unknown selection")


async def _confirm_unsubmitted_quota(
    owner: JarvisOwner, route_selector: RouteSelector, *, attempt_id: UUID | None = None
) -> frozenset[UUID]:
    query = select(
        native_attempt.c.id, native_attempt.c.request["route"].as_string()
    ).where(
        native_attempt.c.conversation_id == owner.scope_id,
        native_attempt.c.fenced_at.is_not(None),
        native_attempt.c.recovery_pending,
        native_attempt.c.terminal_at.is_(None),
        never_submitted,
    )
    if attempt_id is not None:
        query = query.where(native_attempt.c.id == attempt_id)
    async with owner.database.connect() as connection:
        rows = (await connection.execute(query)).all()
    confirmed: set[UUID] = set()
    for identifier, route in rows:
        if route not in NATIVE_ROUTES:
            raise NativeDefect("unsubmitted attempt lacks its prepared route")
        if await route_selector.included_exhausted(route):
            confirmed.add(identifier)
    return frozenset(confirmed)


async def _settle_failed_opening(
    owner: JarvisOwner,
    request: NativeRequest,
    protocol_fault: bool,
    cancellation: CancellationToken,
    *,
    route_selector: RouteSelector,
    workspace: WorkspaceHost | None,
    recover_action: RecoverAction | None,
) -> ProductSettlement:
    identifier = UUID(request.attempt_id)
    async with owner.database.connect() as connection:
        row = (
            await connection.execute(
                select(native_attempt.c.terminal_at, native_loss_product).where(
                    native_attempt.c.id == identifier,
                    native_attempt.c.conversation_id == owner.scope_id,
                )
            )
        ).one_or_none()
    if row is None and protocol_fault:
        (opening_input,) = request.input_ids
        parked = await park_unadmitted_input(
            owner, UUID(opening_input), cancellation, "native protocol requires repair"
        )
        return ProductSettlement(eligibility_changed=parked)
    if row is not None and row[0] is not None and not row[1]:
        return await _settle_native_product(
            owner,
            request.attempt_id,
            recovering=True,
            workspace=workspace,
            recover_action=recover_action,
        )
    confirmed = await _confirm_unsubmitted_quota(
        owner, route_selector, attempt_id=identifier
    )
    if row is not None:
        await _recover_entered_actions(owner, recover_action, attempt_id=identifier)
    return await consume_fenced_losses(
        owner,
        attempt_id=identifier,
        confirmed_unsubmitted_quota=confirmed,
    )


async def recover_native_products(
    owner: JarvisOwner,
    *,
    route_selector: RouteSelector | None = None,
    workspace: WorkspaceHost | None = None,
    recover_action: RecoverAction | None = None,
    settle_losses: bool = True,
) -> None:
    """Fence abandoned authority, drain original seals, then account for lost turns."""
    async with owner.database.begin() as connection:
        await lock_conversation(connection, owner.scope_id)
        fenced = (
            await connection.scalar(
                update(native_attempt)
                .where(
                    native_attempt.c.conversation_id == owner.scope_id,
                    active_native_attempt,
                    native_attempt.c.request["schema_version"].as_string()
                    != ACP_REQUEST_SCHEMA,
                )
                .values(fenced_at=func.now())
                .returning(native_attempt.c.id)
            )
        ) is not None
    counts: Counter[str] = Counter()
    try:
        while True:
            async with owner.database.connect() as connection:
                row = (
                    await connection.execute(
                        select(
                            native_attempt.c.id,
                            native_loss_product.label("lost"),
                            native_attempt.c.local_outcome["neon_refusal"]["reason"]
                            .as_string()
                            .label("neon_refused"),
                        )
                        .where(
                            native_attempt.c.conversation_id == owner.scope_id,
                            native_attempt.c.terminal_at.is_not(None),
                            native_attempt.c.request["schema_version"].as_string()
                            != ACP_REQUEST_SCHEMA,
                            native_attempt.c.product_outcome.is_(None),
                            true()
                            if settle_losses
                            else native_attempt.c.terminal["status"].as_string()
                            == "succeeded",
                        )
                        .order_by(native_attempt.c.attempt_seq)
                        .limit(1)
                    )
                ).one_or_none()
            if row is None:
                break
            identifier = row.id
            try:
                if row.neon_refused:
                    result = await _mark_stale(
                        owner, identifier, "neon_" + row.neon_refused
                    )
                elif row.lost:
                    await _recover_entered_actions(
                        owner, recover_action, attempt_id=identifier
                    )
                    result = await consume_fenced_losses(owner, attempt_id=identifier)
                else:
                    result = await _settle_native_product(
                        owner,
                        str(identifier),
                        recovering=True,
                        workspace=workspace,
                        recover_action=recover_action,
                    )
            except Exception as error:
                log_native_failure(
                    LOGGER, error, attempt_id=str(identifier), boundary="terminal"
                )
                error.add_note(f"recovering sealed native attempt {identifier}")
                raise
            if result.status is not None:
                counts[result.status] += 1
        if settle_losses:
            await _recover_entered_actions(owner, recover_action)
            confirmed = (
                None
                if route_selector is None
                else await _confirm_unsubmitted_quota(owner, route_selector)
            )
            await consume_fenced_losses(owner, confirmed_unsubmitted_quota=confirmed)
    finally:
        if fenced or counts:
            LOGGER.info(
                "native recovery: fenced=%d committed=%d failed=%d stale=%d",
                int(fenced),
                counts["committed"],
                counts["failed"],
                counts["stale"],
            )


async def _recover_entered_actions(
    owner: JarvisOwner,
    recover_action: RecoverAction | None,
    *,
    attempt_id: UUID | None = None,
) -> None:
    if recover_action is None:
        return
    query = (
        select(action.c.id)
        .join(native_invocation, native_invocation.c.action_id == action.c.id)
        .join(native_attempt, native_attempt.c.id == native_invocation.c.attempt_id)
        .where(
            native_attempt.c.conversation_id == owner.scope_id,
            native_attempt.c.fenced_at.is_not(None),
            native_attempt.c.product_outcome.is_(None),
            action.c.status == "executing",
        )
        .distinct()
    )
    if attempt_id is not None:
        query = query.where(native_attempt.c.id == attempt_id)
    async with owner.database.connect() as connection:
        originals = (await connection.scalars(query)).all()
    for identifier in originals:
        await recover_action(identifier, allow_queued_execution=False)


async def neon_paid_ready(
    owner: JarvisOwner, control: NeonControl
) -> DeferredRoute | None:
    """Coalesce refill probes on the original refusal row."""
    now = datetime.now(UTC)
    if not await control.available():
        return DeferredRoute("google_neon", "route_unavailable", now)
    async with owner.database.begin() as connection:
        await lock_conversation(connection, owner.scope_id)
        if await connection.scalar(latest_control(owner.scope_id)) == "pause":
            return DeferredRoute("google_neon", "owner_paused", now)
        row = (
            await connection.execute(
                select(native_attempt.c.id, native_attempt.c.local_outcome)
                .where(
                    native_attempt.c.conversation_id == owner.scope_id,
                    native_attempt.c.local_outcome.has_key("neon_capacity"),
                )
                .order_by(native_attempt.c.attempt_seq.desc())
                .limit(1)
                .with_for_update()
            )
        ).one_or_none()
        if row is None:
            return None
        local = row.local_outcome
        evidence = local["neon_capacity"]
        if evidence["status"] == "ready":
            return None
        check_after = datetime.fromisoformat(evidence["check_after"])
        if check_after > now:
            return DeferredRoute("google_neon", evidence["status"], now, check_after)
        if not evidence["requires_billing_probe"]:
            return None
        next_check = now + NEON_REFILL_INTERVAL
        await connection.execute(
            update(native_attempt)
            .where(native_attempt.c.id == row.id)
            .values(
                local_outcome={
                    **local,
                    "neon_capacity": {
                        **evidence,
                        "check_after": next_check.isoformat(),
                    },
                }
            )
        )
    probe = await control.probe()
    check_after = now + max(
        NEON_REFILL_INTERVAL, timedelta(seconds=probe.retry_after or 0)
    )
    async with owner.database.begin() as connection:
        await lock_conversation(connection, owner.scope_id)
        await connection.execute(
            update(native_attempt)
            .where(
                native_attempt.c.id == row.id,
                native_attempt.c.local_outcome["neon_capacity"][
                    "check_after"
                ].as_string()
                == next_check.isoformat(),
            )
            .values(
                local_outcome=native_attempt.c.local_outcome.op("||")(
                    {
                        "neon_capacity": {
                            "status": probe.status,
                            "requires_billing_probe": True,
                            "check_after": check_after.isoformat(),
                        }
                    }
                )
            )
        )
    return (
        None
        if probe.status == "ready"
        else DeferredRoute("google_neon", probe.status, now, check_after)
    )


async def _mark_stale(
    owner: JarvisOwner, attempt_id: UUID, reason: str
) -> ProductSettlement:
    async with owner.database.begin() as connection:
        await lock_conversation(connection, owner.scope_id)
        updated = await connection.scalar(
            update(native_attempt)
            .where(
                native_attempt.c.id == attempt_id,
                native_attempt.c.terminal_at.is_not(None),
                native_attempt.c.product_outcome.is_(None),
            )
            .values(
                product_outcome={"status": "stale", "reason": reason},
                recovery_pending=False,
            )
            .returning(native_attempt.c.id)
        )
    return ProductSettlement("stale" if updated is not None else None)


async def _settle_native_product(
    owner: JarvisOwner,
    attempt_id: str,
    *,
    recovering: bool = False,
    workspace: WorkspaceHost | None = None,
    recover_action: RecoverAction | None = None,
) -> ProductSettlement:
    async with owner.database.connect() as connection:
        turn = await recover_sealed_turn(connection, owner.scope_id, attempt_id)
    if turn is None:
        raise NativeDefect("product settlement lacks a sealed native terminal")
    if turn.terminal.status != "succeeded":
        await _recover_entered_actions(
            owner, recover_action, attempt_id=UUID(attempt_id)
        )
        return await fail_native_product(owner, turn)
    try:
        final = turn.decode_final()
        rendered = render_terminal(final)
    except (TypeError, ValueError, OutputSchemaMismatch) as error:
        log_native_failure(LOGGER, error, attempt_id=attempt_id, boundary="terminal")
        return await fail_native_product(
            owner,
            turn,
            FINAL_CONTENT_REJECTED,
        )
    try:
        return await commit_product(
            owner.database,
            owner,
            turn,
            final,
            rendered,
            recovering=recovering,
            workspace=workspace,
        )
    except NativeContentDefect as error:
        log_native_failure(LOGGER, error, attempt_id=attempt_id, boundary="terminal")
        return await fail_native_product(owner, turn, "native protocol requires repair")
    except StaleNativeProduct:
        return await _mark_stale(owner, UUID(attempt_id), "request_authority_changed")


async def _recover_native_note_saves(
    owner: JarvisOwner, memory: MemoryService, after: str | None = None
) -> str | None:
    """Retry an interrupted lookup first unless it already had a full sweep."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + MEMORY_SAVE_NOTE_SPEC.limits.deadline_seconds
    position = read_position.c.position
    query = (
        select(
            position,
            native_invocation.c.id,
            native_invocation.c.frozen_contract,
            native_invocation.c.proposal,
        )
        .select_from(native_invocation)
        .join(native_attempt, native_attempt.c.id == native_invocation.c.attempt_id)
        .join(read_position, original_read_position())
        .where(
            native_attempt.c.conversation_id == owner.scope_id,
            or_(
                native_attempt.c.fenced_at.is_not(None),
                native_attempt.c.product_outcome.is_not(None),
            ),
            native_invocation.c.tool_id == "memory.save_note",
            native_invocation.c.validation == "accepted",
            or_(
                read_position.c.state == "dispatched",
                (read_position.c.state == "completed")
                & native_invocation.c.reply_receipt.is_(None),
            ),
        )
    )
    if after is not None:
        query = query.order_by(position <= after)
    query = query.order_by(position)

    completed = 0
    current = after
    try:
        async with asyncio.timeout_at(deadline):
            async with owner.database.connect() as connection:
                rows = (await connection.execute(query)).mappings().all()
            recorder = PostgresReadRecorder(owner.database)
            for row in rows:
                if loop.time() >= deadline:
                    return after
                current = row["position"]
                await _reconcile_note_save(owner, memory, recorder, row, deadline)
                after = current
                completed += 1
    except (TimeoutError, MemoryError) as exc:
        if isinstance(exc, MemoryError) and exc.code != "unavailable":
            raise
        return current if completed == 0 else after
    return None


async def _reconcile_note_save(
    owner: JarvisOwner,
    memory: MemoryService,
    recorder: PostgresReadRecorder,
    row: RowMapping,
    deadline: float,
) -> None:
    """Reconcile a dead attempt without changing an observed callback reply."""
    if row["frozen_contract"]["effect"] != "Write":
        raise NativeDefect("local note recovery requires the original Write contract")
    position = InvocationPosition(row["position"])
    arguments = row["proposal"]["arguments"]
    contract = {
        "tool_id": "memory.save_note",
        "tool_contract_revision": row["frozen_contract"]["tool_contract_revision"],
        "policy_revision": row["frozen_contract"]["policy_revision"],
        "plan_revision": row["frozen_contract"]["plan_revision"],
        "input_digest": raw_input_digest(ParsedJson(arguments)),
        "replay_policy": ReplayPolicy.ReDispatchable.value,
    }
    result = await recorder.recover_committed_note_save(
        position=position,
        arguments=arguments,
        contract=contract,
        memory=memory,
        deadline=deadline,
    )
    if result is None:
        return
    receipt = completed_tool_result(result, HostRef(str(position)))
    async with owner.database.begin() as connection:
        await lock_conversation(connection, owner.scope_id)
        await connection.execute(
            update(native_invocation)
            .where(
                native_invocation.c.id == row["id"],
                native_invocation.c.reply_receipt.is_(None),
            )
            .values(
                read_position=str(position),
                reply_receipt={
                    "type": "tool_result_ref",
                    "result_ref": str(position),
                    "host_ref": str(position),
                    "wire_text": receipt.model_text,
                    "success": result["type"] == "Success",
                },
                reply_recorded_at=datetime.now(UTC),
            )
        )


def _uuid_array(ids: Iterable[UUID]):
    # A causal history is one parameter regardless of how many messages it names.
    return literal(list(ids), message.c.control_targets.type)


async def native_receipt_context(
    owner: JarvisOwner,
    *,
    input_ids: tuple[InputId, ...],
    connection: AsyncConnection | None = None,
) -> PromptSections:
    """Frame operative facts and the inventory of recorded observations."""
    selected_ids = tuple(map(UUID, input_ids))
    async with (
        owner.database.connect()
        if connection is None
        else nullcontext(connection) as connection
    ):
        component_ids = await causal_component_ids(connection, selected_ids)
        component = _uuid_array(component_ids)
        in_component = message.c.id == component.any_()
        stopped = await connection.execute(
            select(message.c.id, message.c.trace["native_attempt_id"]).where(
                message.c.source_conversation_id == owner.scope_id,
                in_component,
                message.c.request_state == "stopped",
            )
        )
        stopped_inputs = {str(identifier): attempt for identifier, attempt in stopped}
        attempts = {
            UUID(value) for value in stopped_inputs.values() if value is not None
        }
        seals = []
        if attempts:
            rows = await connection.execute(
                select(
                    native_attempt.c.id,
                    native_attempt.c.product_outcome,
                    native_attempt.c.request["input_ids"].label("input_ids"),
                )
                .where(
                    native_attempt.c.id == _uuid_array(attempts).any_(),
                    native_attempt.c.conversation_id == owner.scope_id,
                )
                .order_by(native_attempt.c.attempt_seq)
            )
            seals = [
                row
                for row in rows.mappings()
                if row["product_outcome"] is not None
                and row["product_outcome"].get("status") == "committed"
                and any(
                    item["disposition"] == "stop" and item["input_id"] in stopped_inputs
                    for item in row["product_outcome"].get("input_outcomes", ())
                )
            ]
        membership = [
            in_component,
            message.c.control_targets.overlap(component),
            message.c.id
            == latest_control(owner.scope_id)
            .with_only_columns(message.c.id)
            .correlate(None)
            .scalar_subquery(),
        ]
        if seals:
            related: set[UUID] = set()
            for seal in seals:
                related.update(map(UUID, seal["input_ids"]))
                if seal["product_outcome"].get("response_id") is not None:
                    related.add(UUID(seal["product_outcome"]["response_id"]))
            deliveries = select(native_input_delivery.c.message_id).where(
                native_input_delivery.c.attempt_id
                == _uuid_array(seal["id"] for seal in seals).any_(),
                proven_native_delivery,
            )
            membership.extend(
                (
                    message.c.id == _uuid_array(related).any_(),
                    message.c.id.in_(deliveries),
                )
            )
        context = await connection.execute(
            select(message)
            .where(
                message.c.source_conversation_id == owner.scope_id,
                message.c.id != _uuid_array(selected_ids).all_(),
                or_(*membership),
            )
            .order_by(in_component.desc(), message.c.created_at, message.c.id)
        )
        records: list[dict[str, object]] = [
            {
                "kind": "canonical_request_context",
                "delivery": "context_only",
                "message_id": str(row["id"]),
                "role": row["role"],
                "source": row["source"],
                "source_timestamp": row["created_at"].isoformat(),
                "observed_at": row["trace"].get("observed_at"),
                "parent_request_id": str(row["parent_request_id"])
                if row["parent_request_id"]
                else None,
                "request_state": row["request_state"],
                "wait_reason": row["wait_reason"],
                "processing_parked_at": row["processing_parked_at"].isoformat()
                if row["processing_parked_at"]
                else None,
                "control_kind": row["control_kind"],
                "trace": row["trace"],
                **home_context(row["home"]),
                "text": row["text"],
            }
            for row in context.mappings()
        ]
        if owner.nexus_account_id is not None:
            inputs = message.alias("selected_inputs")
            earliest = (
                select(func.min(inputs.c.created_at))
                .where(
                    inputs.c.id == _uuid_array(selected_ids).any_(),
                    inputs.c.role == "owner",
                )
                .scalar_subquery()
            )
            previous = (
                await connection.execute(
                    select(message.c.id, message.c.home["sources_v1"].label("sources"))
                    .where(
                        message.c.source_conversation_id == owner.scope_id,
                        message.c.role == "assistant",
                        message.c.source == "native_final",
                        message.c.created_at < earliest,
                    )
                    .order_by(message.c.created_at.desc(), message.c.id.desc())
                    .limit(1)
                )
            ).one_or_none()
            values = cast(object, previous[1]) if previous is not None else None
            if previous is not None and isinstance(values, list):
                slots: list[dict[str, object]] = []
                for number, value in enumerate(cast(list[object], values), 1):
                    if not isinstance(value, dict):
                        continue
                    source = cast(dict[str, object], value)
                    if (
                        source.get("kind") == "nexus"
                        and source.get("state") == "available"
                        and source.get("account_id") == owner.nexus_account_id
                    ):
                        slots.append(
                            {
                                "slot": number,
                                "title": source["title"],
                                "location_label": source.get("location_label"),
                            }
                        )
                if slots:
                    records.append(
                        {
                            "kind": "previous_nexus_reply",
                            "reply_id": str(previous.id),
                            "slots": slots,
                        }
                    )
        records.extend(
            {
                "kind": "stop_settlement",
                "attempt_id": str(row["id"]),
                "product_outcome": row["product_outcome"],
            }
            for row in seals
        )
        retired = retired_worker_predicate(
            action.c.tool_name,
            action.c.execution_contract["implementation_revision"].as_string(),
        )
        action_ids: list[str] = []
        for row in await connection.execute(
            select(
                action.c.id,
                action.c.tool_name,
                action.c.origin_message_id,
                action.c.status,
                action.c.attempts,
                case(
                    (
                        or_(
                            retired,
                            action.c.execution_contract["schema_version"]
                            .as_string()
                            .is_(None),
                        ),
                        None,
                    ),
                    else_=action.c.arguments,
                ).label("arguments"),
            )
            .where(action.c.origin_message_id.in_(component_ids))
            .order_by(action.c.created_at, action.c.id)
        ):
            action_ids.append(str(row.id))
            records.append(
                dict(
                    kind="accepted_action",
                    action_ref=str(row.id),
                    request_ref=str(row.origin_message_id),
                    tool_id=row.tool_name,
                    status=row.status,
                    attempts=row.attempts,
                    arguments=row.arguments,
                )
            )
        joined = native_invocation.join(
            native_attempt, native_attempt.c.id == native_invocation.c.attempt_id
        )
        scope = receipt_scope(owner.scope_id, component_ids)
        # An owner can decide a commitment from a separate request. Either fact
        # leads to the same immutable local receipt, including after replay.
        reply = native_invocation.c.reply_receipt
        decision = reply["result"]["value"]
        approvals = await connection.scalars(
            select(decision)
            .select_from(joined)
            .where(
                native_attempt.c.conversation_id == owner.scope_id,
                native_invocation.c.tool_id == "approval.respond",
                reply["type"].as_string() == "local_result",
                reply["result"]["type"].as_string() == "Success",
                or_(
                    decision["action_id"].as_string().in_(action_ids),
                    decision["owner_message_id"]
                    .as_string()
                    .in_(tuple(map(str, component_ids))),
                ),
            )
            .distinct()
            .order_by(decision)
        )
        records.extend(
            {"kind": "approval_decision", **approval} for approval in approvals
        )
        counts = await connection.execute(
            select(native_invocation.c.tool_id, func.count())
            .select_from(joined)
            .where(*scope)
            .group_by(native_invocation.c.tool_id)
            .order_by(native_invocation.c.tool_id)
        )
        records.append(
            {
                "kind": "receipt_inventory",
                "counts": dict(counts.tuples().all()),
                "lookup": (
                    "use receipt.read with a delivered request_ref to page and open "
                    "originals. inventory counts do not establish coverage."
                ),
            }
        )
        for row in await connection.execute(
            select(
                native_invocation.c.id,
                native_invocation.c.tool_id,
                native_invocation.c.proposal["arguments"].label("arguments"),
                read_position.c.state,
            )
            .select_from(joined.join(read_position, original_read_position()))
            .where(
                *scope,
                read_position.c.state.in_(("dispatched", "uncertain")),
                read_position.c.contract["replay_policy"].as_string()
                == ReplayPolicy.BilledOnce.value,
            )
            .order_by(native_attempt.c.attempt_seq, native_invocation.c.ordinal)
        ):
            records.append(
                dict(
                    kind="unresolved_paid_read",
                    invocation_id=str(row.id),
                    tool_id=row.tool_id,
                    state=row.state,
                    arguments=row.arguments,
                )
            )
    return PromptSections(
        (
            PromptSection(
                PromptSectionKind("recorded_tool_observations"), (), PromptJson(records)
            ),
        )
    )


__all__ = [
    "NativeInputs",
    "NativeRunOutcome",
    "NativeRunner",
    "fit_native_input",
    "native_receipt_context",
    "opening_memory_prefix",
    "recover_native_products",
]
