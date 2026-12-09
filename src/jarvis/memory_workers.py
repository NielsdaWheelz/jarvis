"""Conversation pairing, binary compression, and disposable dreaming."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import cast
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from llm_agent_kernel import (
    AgentDefinition,
    CancellationToken,
    ContextLimitExceeded,
    HostInput,
    InputId,
    OneShotCompleted,
    OneShotStopKind,
    ProviderConfiguration,
    ProviderSessionPort,
    RunId,
    TransientModelDecisions,
    bootstrap_context,
    run_one_shot,
)
from llm_agent_kernel.events import EventKind, KernelEvent
from llm_tools import (
    Available,
    DeclaredToolFailure,
    ExecutionContext,
    FrozenToolPlan,
    HandlerSuccess,
    PolicyEpoch,
    Principal,
    PromptJson,
    PromptSection,
    PromptSectionKind,
    PromptSections,
    PromptText,
    ReplayPolicy,
    ToolBinding,
    ToolCatalog,
    ToolFamily,
    canonical_json_bytes,
)
from provider_runtime.agent_runtime import thaw_json_value
from pydantic import JsonValue, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from universal_memory import (
    DreamResult,
    MemoryError,
    render_dream_view,
    tree,
)
from universal_memory.policy import (
    COMPACTION_RETRY_SECONDS,
    NODE_HARD_BYTES,
    NODE_TARGET_BYTES,
)
from universal_memory.schema import memory_state
from universal_memory.tools import PAIR_SEARCH_SPEC, MemoryToolFailure
from universal_memory.types import PairSearchInput, PairSearchResult

from jarvis.admission import ExactToolBudgetFactory, JarvisOwner
from jarvis.db import message
from jarvis.definitions import build_pairing_role, pairing_role_revision
from jarvis.kernel import DeferredRoute, EmptyToolDispatcher, RouteSelector
from jarvis.memory_dispatch import MemoryToolDispatcher
from jarvis.memory_rpc import MemoryServiceError
from jarvis.memory_service import INDEX_INTERVAL_SECONDS, MemoryService
from jarvis.messages import latest_control
from jarvis.work_schedule import resolve_civil

LOGGER = logging.getLogger(__name__)
_OFFLINE_STALL_SECONDS = tree.WORK_LEASE_SECONDS + INDEX_INTERVAL_SECONDS


class _MemoryFailureEvents:
    def __init__(self, task: tree.WorkTask | None = None) -> None:
        self.task = task

    def emit(self, event: KernelEvent) -> None:
        if event.kind is EventKind.validation and self.task is not None:
            validation = {item.name: item.value for item in event.attributes}
            if validation.get("valid") is not False:
                return
            code = validation.get("field_0")
            data = {
                key: validation[key]
                for key in ("failure_stage", "extra_fields", "unmapped")
                if key in validation
            }
            LOGGER.warning(
                "compaction invalid form %s",
                canonical_json_bytes(
                    {
                        "run_id": str(event.run_id),
                        "work_id": self.task.work_id,
                        "kind": self.task.kind,
                        "field_code": code,
                        **data,
                    }
                ).decode("utf-8"),
            )
            return
        if event.kind is not EventKind.outcome:
            return
        attributes = {
            item.name: item.value
            for item in event.attributes
            if item.name
            in {
                "failure_site",
                "failure_kind",
                "failure_code",
                "failure_frame_count",
                "failure_module_0",
                "failure_function_0",
                "failure_line_0",
                "failure_module_1",
                "failure_function_1",
                "failure_line_1",
            }
        }
        if attributes.get("failure_site") not in {
            "bootstrap_context",
            "provider_configuration",
            "kernel_configuration",
        }:
            budget_limit = next(
                (
                    item.value
                    for item in event.attributes
                    if item.name == "budget_limit"
                ),
                None,
            )
            if budget_limit not in {
                "provider_turns",
                "cooperative_seconds",
                "provider_input_tokens",
                "provider_output_tokens",
                "native_turn_timeout",
            }:
                return
            attributes = {"budget_limit": budget_limit}
        LOGGER.warning(
            "memory kernel failure %s",
            canonical_json_bytes({"run_id": str(event.run_id), **attributes}).decode(
                "utf-8"
            ),
        )


@dataclass(frozen=True, slots=True)
class _RetryWork:
    code: str
    charge: bool = True


class MemoryWorker:
    def __init__(
        self,
        *,
        definition: AgentDefinition,
        plan: FrozenToolPlan,
        owner: JarvisOwner,
        provider: ProviderSessionPort,
        memory: MemoryService,
        routes: RouteSelector,
        owner_timezone: str,
    ) -> None:
        self.definition, self.plan = definition, plan
        self.owner, self.provider, self.memory = owner, provider, memory
        self.routes = routes
        self.owner_timezone = owner_timezone
        self.pairing_revision = pairing_role_revision(definition.provider)

    async def next_due_at(self) -> datetime | None:
        async with self.owner.database.connect() as connection:
            return await tree.compaction_due(connection)

    async def ensure_ready(self, cutoff: int, cancellation: CancellationToken) -> None:
        """Drain this frozen prefix under the offline writer and embedding grants."""
        loop = asyncio.get_running_loop()
        deadline = loop.time()
        previous: tuple[int, ...] = ()
        idle = False
        while not cancellation.cancelled:
            if idle or loop.time() >= deadline:
                async with self.owner.database.connect() as connection:
                    delay = 0.0
                    status = await tree.compaction_status(connection, cutoff)
                    work = status["work"]
                    progress = (
                        status["through"],
                        *(work[kind]["done"] for kind in work),
                    )
                    if progress != previous:
                        previous = progress
                        deadline = loop.time() + _OFFLINE_STALL_SECONDS
                    if idle:
                        try:
                            await tree.verify_pairing(connection, cutoff)
                        except MemoryError as error:
                            if error.code not in {
                                "compaction_blocked",
                                "pairing_index_pending",
                                "pairing_parked_embeddings",
                            }:
                                raise
                            reason = error.code
                        else:
                            return
                        due = await tree.compaction_due(
                            connection, cutoff, include_embeddings=True
                        )
                        now = datetime.now(UTC)
                        if due is None:
                            if work["leaf"]["failed"] or work["pair"]["failed"]:
                                raise MemoryError("compaction_parked")
                            raise MemoryError(reason)
                        delay = (due - now).total_seconds()
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise MemoryError("compaction_wait_exhausted")
                if delay > 0:
                    try:
                        await asyncio.wait_for(
                            cancellation.wait(), min(delay, remaining)
                        )
                    except TimeoutError:
                        pass
                    continue
            cognitive = await self.compact_one(cancellation, cutoff=cutoff)
            if cancellation.cancelled:
                break
            embedded = await self.memory.index_node_batch(cutoff=cutoff)
            idle = not cognitive and not embedded
        raise MemoryError("compaction_blocked")

    async def compact_one(
        self,
        cancellation: CancellationToken,
        *,
        cutoff: int | None = None,
    ) -> bool:
        control_sequence = latest_control(self.owner.scope_id).with_only_columns(
            message.c.control_sequence
        )
        definition = self.definition
        permit = self.owner.permit("jarvis-compaction:" + str(uuid4()))
        self.owner.require_issuer(permit)
        async with self.owner.database.begin() as connection:
            control = await connection.scalar(control_sequence)
            batch = await self.memory.library.next_compaction(
                connection,
                cutoff=cutoff,
                role_revision=definition.session_compatibility_revision,
                select_role_revision=self.pairing_revision,
            )
            if cancellation.cancelled:
                await connection.rollback()
                return False
            if batch is None:
                return False
            copied = bool(batch.copies)
            if copied:
                await self.memory.library.complete_compaction(
                    connection, replace(batch, tasks=()), {}
                )
        if not batch.tasks:
            return copied or batch.progressed
        (task,) = batch.tasks
        batch = replace(batch, copies=())
        may_have_submitted = False
        preempted = False
        try:
            selected = await self.routes.choose_route("compactor")
            answer: OneShotCompleted | _RetryWork
            if isinstance(selected, DeferredRoute):
                answer = _RetryWork("route_deferred", charge=False)
            else:
                assert isinstance(selected.provider, ProviderConfiguration)
                search_error: MemoryServiceError | None = None
                dispatcher: EmptyToolDispatcher | MemoryToolDispatcher
                payload: dict[str, JsonValue]
                if task.kind == "select":

                    async def search(
                        value: PairSearchInput, _context: ExecutionContext
                    ) -> HandlerSuccess[PairSearchResult]:
                        nonlocal search_error
                        try:
                            matches = await self.memory.search_pair(
                                task.work_id, task.claim, value
                            )
                        except MemoryServiceError as error:
                            search_error = error
                            raise DeclaredToolFailure(
                                MemoryToolFailure.model_validate({"code": error.code}),
                                actual_attempts=error.actual_attempts,
                            ) from None
                        search_error = None
                        return HandlerSuccess(matches, actual_attempts=1)

                    binding = ToolBinding(
                        spec=PAIR_SEARCH_SPEC,
                        execute=Available(search),
                        replay_policy=ReplayPolicy.BilledOnce,
                        implementation_revision="jarvis-pair-search-v4",
                        policy_epoch=PolicyEpoch(self.pairing_revision),
                        policy_inputs={"scope": "claimed-unpaired-same-level-roots"},
                    )
                    definition, plan = build_pairing_role(
                        catalog=ToolCatalog.compose(
                            (ToolFamily("memory", (PAIR_SEARCH_SPEC,), (binding,)),)
                        ),
                        provider=selected.provider,
                        owner_timezone=self.owner_timezone,
                    )
                    dispatcher = MemoryToolDispatcher(
                        cutoff=task.context_through,
                        principal=Principal("jarvis-pairing"),
                    )
                    context_kind = "source_conversation"
                    preferred = task.preferred
                    payload = {
                        "source": task.source,
                        "preferred": None
                        if preferred is None
                        else preferred.model_dump(mode="json"),
                        "may_abstain_without_search": task.may_abstain_without_search,
                    }
                else:
                    definition = replace(definition, provider=selected.provider)
                    plan = self.plan
                    dispatcher = EmptyToolDispatcher()
                    context_kind = "historical_memory_view"
                    payload = {
                        "kind": task.kind,
                        "target_bytes": NODE_TARGET_BYTES,
                        "hard_bytes": NODE_HARD_BYTES,
                    }
                    if task.kind == "leaf":
                        payload["source"] = task.source
                    else:
                        payload["children"] = [
                            {"handle": child.handle, "text": child.text}
                            for child in task.children
                        ]
                payload["previous_error"] = task.diagnostic
                instant = datetime.now(UTC)
                run_id = RunId(str(uuid4()))
                inputs = (HostInput(InputId(str(run_id)), PromptSections(()), instant),)
                sections = PromptSections(
                    (
                        PromptSection(
                            PromptSectionKind(context_kind),
                            (),
                            PromptText(task.context),
                        ),
                        PromptSection(
                            PromptSectionKind("compaction_source"),
                            (),
                            PromptJson(payload),
                        ),
                    )
                )
                try:
                    bootstrap_context(definition, inputs, instant, plan, sections)
                except ContextLimitExceeded:
                    answer = _RetryWork("context_too_large")
                else:
                    await self.owner.require_current(permit)
                    if cancellation.cancelled:
                        return False
                    may_have_submitted = True
                    outcome = await run_one_shot(
                        decisions=TransientModelDecisions(),
                        run_id=run_id,
                        definition=definition,
                        inputs=inputs,
                        as_of=instant,
                        plan=plan,
                        source_sections=sections,
                        owner=self.owner,
                        permit=permit,
                        provider=self.provider,
                        dispatcher=dispatcher,
                        budget_factory=ExactToolBudgetFactory(),
                        cancellation=cancellation,
                        field_diagnostics=True,
                        event_sink=_MemoryFailureEvents(task),
                    )
                    LOGGER.info(
                        "compaction work=%d kind=%s input=%d output=%d "
                        "turns=%d outcome=%s",
                        task.work_id,
                        task.kind,
                        outcome.metrics.usage.input_tokens,
                        outcome.metrics.usage.output_tokens,
                        outcome.metrics.provider_turns,
                        outcome.type,
                    )
                    if (
                        outcome.type is OneShotStopKind.cancelled
                        and outcome.metrics.provider_turns == 0
                    ):
                        may_have_submitted = False
                        preempted = True
                    if (
                        cancellation.cancelled
                        or outcome.type is OneShotStopKind.cancelled
                    ):
                        return False
                    if isinstance(outcome, OneShotCompleted):
                        answer = (
                            outcome
                            if search_error is None
                            else _RetryWork(
                                f"pair_search_{search_error.code}",
                                charge=search_error.code != "rate_limited",
                            )
                        )
                    elif outcome.type is OneShotStopKind.quota_exhausted:
                        self.routes.opening_failed(selected.route)
                        answer = _RetryWork("quota_exhausted", charge=False)
                    else:
                        answer = _RetryWork(outcome.type.value)
            self.owner.require_issuer(permit)
            async with self.owner.database.begin() as connection:
                if (
                    cancellation.cancelled
                    or await connection.scalar(control_sequence) != control
                ):
                    preempted = True
                    return False
                if isinstance(answer, OneShotCompleted):
                    if task.kind == "select":
                        issued_id = cast(Mapping[str, str | None], answer.result)[
                            "partner_id"
                        ]
                        try:
                            await tree.complete_pair_choice(
                                connection,
                                task,
                                None if issued_id is None else int(issued_id),
                                merge_role_revision=self.definition.session_compatibility_revision,
                            )
                        except MemoryError as error:
                            if error.code == "pair_search_pending_index":
                                answer = _RetryWork(error.code, charge=False)
                            elif error.code == "invalid_input":
                                answer = _RetryWork("invalid_partner_decision")
                            else:
                                raise
                    else:
                        summary = cast(Mapping[str, str], answer.result)["summary"]
                        await self.memory.library.complete_compaction(
                            connection, batch, {task.work_id: summary}
                        )
                if isinstance(answer, _RetryWork):
                    await tree.record_compaction_failure(
                        connection,
                        task,
                        answer.code,
                        defer_seconds=COMPACTION_RETRY_SECONDS,
                        charge=answer.charge,
                    )
                if cancellation.cancelled:
                    await connection.rollback()
                    return False
            return copied or not isinstance(answer, _RetryWork) or answer.charge
        except asyncio.CancelledError:
            preempted = True
            raise
        finally:
            if not may_have_submitted and (preempted or cancellation.cancelled):
                async with self.owner.database.begin() as connection:
                    await tree.release_compaction_claim(connection, task)

    async def run_one(self, cancellation: CancellationToken) -> bool:
        try:
            if cancellation.cancelled:
                return False
            if await self.memory.project_pending():
                return True
            return await self.compact_one(cancellation)
        except (MemoryError, SQLAlchemyError) as error:
            LOGGER.warning(
                "memory background did not complete: type=%s", type(error).__name__
            )
            return False


@dataclass(frozen=True, slots=True)
class DreamerRunCompleted:
    run_id: str
    created_note_ids: tuple[UUID, ...]
    seed_start: int
    seed_end: int
    provider_turns: int


class DreamerWorker:
    def __init__(
        self,
        *,
        definition: AgentDefinition,
        plan: FrozenToolPlan,
        owner: JarvisOwner,
        provider: ProviderSessionPort,
        memory: MemoryService,
        routes: RouteSelector,
        owner_timezone: str,
        nightly_time: time,
    ) -> None:
        self.definition, self.plan = definition, plan
        self.owner, self.provider, self.memory = owner, provider, memory
        self.routes = routes
        self.timezone = ZoneInfo(owner_timezone)
        self.nightly_time = nightly_time.replace(fold=0)

    async def run_one(self, cancellation: CancellationToken) -> bool:
        try:
            completed = await self.run_at(
                as_of=datetime.now(UTC), cancellation=cancellation, nightly=True
            )
        except (MemoryError, SQLAlchemyError) as error:
            LOGGER.warning("dream did not complete: type=%s", type(error).__name__)
            return False
        return completed is not None and completed.seed_end > completed.seed_start

    async def run_at(
        self,
        *,
        as_of: datetime,
        cancellation: CancellationToken,
        nightly: bool = False,
    ) -> DreamerRunCompleted | None:
        if cancellation.cancelled:
            return None
        run_id = str(uuid4())
        permit = self.owner.permit("jarvis-dream:" + run_id)
        await self.owner.require_current(permit)
        control_query = select(func.max(message.c.control_sequence)).where(
            message.c.source_conversation_id == self.owner.scope_id
        )
        occurrence = None
        if nightly:
            # A UTC offset is less than a day. Start at the last possible
            # nominal date and compare resolved instants across clock changes.
            bound = as_of.astimezone(UTC)
            day = date.fromordinal(min(bound.toordinal() + 1, date.max.toordinal()))
            while datetime.combine(day, self.nightly_time, self.timezone) > bound:
                day -= timedelta(days=1)
            occurrence = resolve_civil(day, self.nightly_time, self.timezone)
        async with self.memory.database.connect() as connection:
            control = await connection.scalar(control_query)
            if occurrence is not None:
                previous = await connection.scalar(
                    select(memory_state.c.last_nightly_attempt_at)
                )
                if previous is not None and previous >= occurrence:
                    return None
        pending = await self.memory.pending_publication()
        await self.memory.project_pending(pending)
        cutoff = await self.memory.library.cutoff()
        if cancellation.cancelled:
            return None
        seed = await self.memory.library.dream_input(cutoff)
        selected = await self.routes.choose_route("dreamer")
        if isinstance(selected, DeferredRoute):
            return None
        await self.owner.require_current(permit)
        async with self.memory.database.begin() as connection:
            latest = await connection.scalar(control_query)
            if cancellation.cancelled or latest != control:
                return None
            if occurrence is not None and not await self.memory.library.claim_nightly(
                connection, occurrence, attempted_at=as_of
            ):
                return None
        if seed.seed_start == seed.seed_end:
            return DreamerRunCompleted(run_id, (), seed.seed_start, seed.seed_end, 0)
        result, turns = DreamResult(notes=()), 0
        dispatcher = MemoryToolDispatcher(
            cutoff=cutoff, principal=Principal("jarvis-dreamer")
        )
        if seed.nodes:
            sections = [
                PromptSection(
                    PromptSectionKind("historical_memory_view"),
                    (),
                    PromptText(
                        render_dream_view(
                            seed.nodes,
                            seed.seed_start,
                            seed.seed_end,
                            generation=seed.generation,
                        )
                    ),
                )
            ]
            if seed.sample:
                sections.append(
                    PromptSection(
                        PromptSectionKind("historical_memory_view"),
                        (),
                        PromptJson(
                            [item.model_dump(mode="json") for item in seed.sample]
                        ),
                    )
                )
            source = PromptSections(tuple(sections))
            outcome = await run_one_shot(
                decisions=TransientModelDecisions(),
                run_id=RunId(run_id),
                definition=replace(self.definition, provider=selected.provider),
                inputs=(HostInput(InputId(run_id), PromptSections(()), as_of),),
                as_of=as_of,
                plan=self.plan,
                source_sections=source,
                owner=self.owner,
                permit=permit,
                provider=self.provider,
                dispatcher=dispatcher,
                budget_factory=ExactToolBudgetFactory(),
                cancellation=cancellation,
                event_sink=_MemoryFailureEvents(),
            )
            if not isinstance(outcome, OneShotCompleted):
                if (
                    not cancellation.cancelled
                    and outcome.type is OneShotStopKind.quota_exhausted
                ):
                    self.routes.opening_failed(selected.route)
                    await self.routes.observe_personal()
                LOGGER.warning(
                    "dream stopped %s",
                    canonical_json_bytes(
                        {
                            "run_id": run_id,
                            "stop_kind": outcome.type.value,
                            "provider_turns": outcome.metrics.provider_turns,
                            "input_tokens": outcome.metrics.usage.input_tokens,
                            "output_tokens": outcome.metrics.usage.output_tokens,
                            "duration_seconds": outcome.metrics.duration_seconds,
                        }
                    ).decode("utf-8"),
                )
                return None
            if cancellation.cancelled:
                return None
            try:
                result = DreamResult.model_validate_json(
                    canonical_json_bytes(thaw_json_value(outcome.result))
                )
            except ValidationError:
                LOGGER.warning("dream did not complete: code=invalid_result")
                return None
            turns = outcome.metrics.provider_turns
        await self.owner.require_current(permit)
        async with self.memory.database.begin() as connection:
            latest = await connection.scalar(control_query)
            if cancellation.cancelled or latest != control:
                return None
            identifiers = await self.memory.library.complete_dream(
                connection,
                seed,
                result,
                dispatcher.references,
            )
        return DreamerRunCompleted(
            run_id,
            tuple(item.id for item in identifiers),
            seed.seed_start,
            seed.seed_end,
            turns,
        )
