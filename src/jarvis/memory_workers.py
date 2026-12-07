"""Semantic pairing with binary compression and quiet disposable dreaming."""

from __future__ import annotations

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
    ProviderSessionPort,
    RunId,
    TransientModelDecisions,
    bootstrap_context,
    run_one_shot,
)
from llm_agent_kernel.events import EventKind, KernelEvent
from llm_tools import (
    FrozenToolPlan,
    PromptJson,
    PromptSection,
    PromptSectionKind,
    PromptSections,
    PromptText,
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

from jarvis.admission import ExactToolBudgetFactory, JarvisOwner
from jarvis.db import message
from jarvis.kernel import DeferredRoute, EmptyToolDispatcher, RouteSelector
from jarvis.memory_dispatch import MemoryToolDispatcher
from jarvis.memory_service import MemoryService
from jarvis.messages import latest_control
from jarvis.work_schedule import resolve_civil

LOGGER = logging.getLogger(__name__)


class _MemoryFailureEvents:
    def __init__(self, slots: tuple[tuple[str, tree.WorkTask], ...] = ()) -> None:
        self.slots = slots

    def emit(self, event: KernelEvent) -> None:
        if event.kind is EventKind.validation and self.slots:
            validation = {item.name: item.value for item in event.attributes}
            if validation.get("valid") is not False:
                return
            fields: list[JsonValue] = []
            for index, (_, task) in enumerate(self.slots):
                code = validation.get(f"field_{index}")
                if code is not None:
                    fields.append(
                        {
                            "work_id": task.work_id,
                            "kind": task.kind,
                            "code": code,
                        }
                    )
            data = {
                key: validation[key]
                for key in ("failure_stage", "extra_fields", "unmapped")
                if key in validation
            }
            LOGGER.warning(
                "compaction invalid form %s",
                canonical_json_bytes(
                    {"run_id": str(event.run_id), **data, "fields": fields}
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
    ) -> None:
        self.definition, self.plan = definition, plan
        self.owner, self.provider, self.memory = owner, provider, memory
        self.routes = routes

    async def next_due_at(self) -> datetime | None:
        async with self.owner.database.connect() as connection:
            return await tree.compaction_due(connection)

    async def ensure_ready(self, cutoff: int, cancellation: CancellationToken) -> None:
        """Drain this frozen prefix under the offline writer and embedding grants."""
        while not cancellation.cancelled:
            cognitive = await self.compact_one(cancellation, cutoff=cutoff)
            embedded = await self.memory.index_node_batch(cutoff=cutoff)
            if not cognitive and not embedded:
                async with self.owner.database.connect() as connection:
                    await tree.verify_pairing(connection, cutoff)
                return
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
            return bool(batch.copies) or batch.progressed
        (task,) = batch.tasks
        batch = replace(batch, copies=())
        selected = await self.routes.choose_route("compactor")
        code = None
        result = None
        charge = True
        if isinstance(selected, DeferredRoute):
            code = "route_deferred"
            charge = False
        else:
            definition = replace(definition, provider=selected.provider)
            instant = datetime.now(UTC)
            run_id = RunId(str(uuid4()))
            inputs = (HostInput(InputId(str(run_id)), PromptSections(()), instant),)
            sections = PromptSections(
                (
                    PromptSection(
                        PromptSectionKind("historical_memory_view"),
                        (),
                        PromptText(task.context),
                    ),
                    PromptSection(
                        PromptSectionKind("compaction_source"),
                        (),
                        PromptJson(
                            {
                                "kind": task.kind,
                                "children": [child.handle for child in task.children],
                                "source": task.source,
                                "target_bytes": NODE_TARGET_BYTES,
                                "hard_bytes": NODE_HARD_BYTES,
                                "previous_error": task.diagnostic,
                            }
                        ),
                    ),
                )
            )
            try:
                bootstrap_context(definition, inputs, instant, self.plan, sections)
            except ContextLimitExceeded:
                code = "context_too_large"
            else:
                await self.owner.require_current(permit)
                if cancellation.cancelled:
                    return False
                outcome = await run_one_shot(
                    decisions=TransientModelDecisions(),
                    run_id=run_id,
                    definition=definition,
                    inputs=inputs,
                    as_of=instant,
                    plan=self.plan,
                    source_sections=sections,
                    owner=self.owner,
                    permit=permit,
                    provider=self.provider,
                    dispatcher=EmptyToolDispatcher(),
                    budget_factory=ExactToolBudgetFactory(),
                    cancellation=cancellation,
                    field_diagnostics=True,
                    event_sink=_MemoryFailureEvents((("summary", task),)),
                )
                LOGGER.info(
                    "compaction work=%d kind=%s input=%d output=%d outcome=%s",
                    task.work_id,
                    task.kind,
                    outcome.metrics.usage.input_tokens,
                    outcome.metrics.usage.output_tokens,
                    outcome.type,
                )
                if cancellation.cancelled or outcome.type is OneShotStopKind.cancelled:
                    return False
                if isinstance(outcome, OneShotCompleted):
                    proposed = cast(Mapping[str, str], outcome.result)[
                        "summary"
                    ].strip()
                    size = len(proposed.encode())
                    if proposed and size <= NODE_HARD_BYTES:
                        result = proposed
                    else:
                        code = f"invalid_summary_bytes:{size}"
                elif outcome.type is OneShotStopKind.quota_exhausted:
                    self.routes.opening_failed(selected.route)
                    code = "quota_exhausted"
                    charge = False
                else:
                    code = outcome.type.value
        self.owner.require_issuer(permit)
        async with self.owner.database.begin() as connection:
            if (
                cancellation.cancelled
                or await connection.scalar(control_sequence) != control
            ):
                return False
            if result is not None:
                await self.memory.library.complete_compaction(
                    connection, batch, {task.work_id: result}
                )
            else:
                assert code is not None
                await tree.record_compaction_failure(
                    connection,
                    task,
                    code,
                    defer_seconds=COMPACTION_RETRY_SECONDS,
                    charge=charge,
                )
            if cancellation.cancelled:
                await connection.rollback()
                return False
        return charge or copied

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
        dispatcher = MemoryToolDispatcher(cutoff=cutoff)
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
