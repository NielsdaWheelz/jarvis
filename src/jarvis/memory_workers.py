"""Serial chronological compression."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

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
from llm_tools import (
    FrozenToolPlan,
    PromptJson,
    PromptSection,
    PromptSectionKind,
    PromptSections,
    PromptText,
)
from pydantic import JsonValue
from sqlalchemy.exc import SQLAlchemyError
from universal_memory import CompactionTask, MemoryError, Node
from universal_memory.policy import (
    COMPACTION_CALLS,
    COMPACTION_FAILURES,
    COMPACTION_RETRY_SECONDS,
    NODE_HARD_BYTES,
    NODE_TARGET_BYTES,
    clip_utf8,
)

from jarvis.admission import ExactToolBudgetFactory, JarvisOwner
from jarvis.db import message
from jarvis.definitions import COMPACTION_FIELDS
from jarvis.kernel import DeferredRoute, EmptyToolDispatcher, RouteSelector
from jarvis.memory_service import MemoryService
from jarvis.messages import latest_control

LOGGER = logging.getLogger(__name__)


class MemoryWorker:
    def __init__(
        self,
        *,
        definitions: tuple[AgentDefinition, ...],
        plan: FrozenToolPlan,
        owner: JarvisOwner,
        provider: ProviderSessionPort,
        memory: MemoryService,
        routes: RouteSelector,
    ) -> None:
        self.definitions, self.plan = definitions, plan
        self.owner, self.provider, self.memory = owner, provider, memory
        self.routes = routes

    async def compact_one(self, cancellation: CancellationToken) -> bool:
        control_sequence = latest_control(self.owner.scope_id).with_only_columns(
            message.c.control_sequence
        )
        async with self.owner.database.begin() as connection:
            batch = await self.memory.library.next_compaction()
            control = await connection.scalar(control_sequence)
        if batch is None or cancellation.cancelled:
            return False
        copied = bool(batch.copies)
        permit = self.owner.permit("jarvis-compaction:" + str(uuid4()))
        if copied:
            self.owner.require_issuer(permit)
            async with self.owner.database.begin() as connection:
                latest = await connection.scalar(control_sequence)
                if cancellation.cancelled or latest != control:
                    return False
                await self.memory.library.complete_compaction(connection, batch, ())
                if cancellation.cancelled:
                    await connection.rollback()
                    return False
            if not batch.tasks:
                return True
            batch = batch.model_copy(update={"copies": ()})
        selected = await self.routes.choose_route("compactor")
        if isinstance(selected, DeferredRoute):
            return copied

        pending: tuple[CompactionTask, ...] = batch.tasks
        calls = dict.fromkeys(pending, 0)
        failures = calls.copy()
        completed: dict[CompactionTask, Node] = {}
        feedback: dict[CompactionTask, JsonValue] = {}
        park: CompactionTask | None = None
        correction_spent = False
        as_of = datetime.now(UTC)
        while pending:
            if cancellation.cancelled:
                return False
            run_id = RunId(str(uuid4()))
            inputs = (HostInput(InputId(str(run_id)), PromptSections(()), as_of),)
            packet = None
            for arity in range(1, len(pending) + 1):
                definition = replace(
                    self.definitions[arity - 1], provider=selected.provider
                )
                slots = tuple(
                    zip(COMPACTION_FIELDS[:arity], pending[:arity], strict=True)
                )
                proposed = PromptSections(
                    (
                        PromptSection(
                            PromptSectionKind("historical_memory_view"),
                            (),
                            PromptText(batch.context),
                        ),
                        PromptSection(
                            PromptSectionKind("compaction_source"),
                            (),
                            PromptJson(
                                {
                                    "sources": {
                                        name: task.source for name, task in slots
                                    },
                                    "ruler": "-" * NODE_TARGET_BYTES,
                                    "target_bytes": NODE_TARGET_BYTES,
                                    "size_feedback": {
                                        name: feedback[task]
                                        for name, task in slots
                                        if task in feedback
                                    },
                                }
                            ),
                        ),
                    )
                )
                try:
                    bootstrap_context(definition, inputs, as_of, self.plan, proposed)
                except ContextLimitExceeded:
                    break
                packet = definition, slots, proposed
            if packet is None:
                raise MemoryError("compaction_blocked")
            definition, slots, source = packet
            while True:
                self.owner.require_issuer(permit)
                async with self.owner.database.connect() as connection:
                    latest = await connection.scalar(control_sequence)
                if cancellation.cancelled or latest != control:
                    return False
                if not await self.routes.personal_compaction_within_floor():
                    return copied
                outcome = await run_one_shot(
                    decisions=TransientModelDecisions(),
                    run_id=run_id,
                    definition=definition,
                    inputs=inputs,
                    as_of=as_of,
                    plan=self.plan,
                    source_sections=source,
                    owner=self.owner,
                    permit=permit,
                    provider=self.provider,
                    dispatcher=EmptyToolDispatcher(),
                    budget_factory=ExactToolBudgetFactory(),
                    cancellation=cancellation,
                )
                if cancellation.cancelled or outcome.type is OneShotStopKind.cancelled:
                    return False
                if outcome.type is OneShotStopKind.quota_exhausted:
                    self.routes.opening_failed(selected.route)
                    return copied
                for _, task in slots:
                    calls[task] += 1
                if outcome.type is not OneShotStopKind.protocol_error:
                    break
                if correction_spent or any(
                    calls[task] >= COMPACTION_CALLS for _, task in slots
                ):
                    break
                correction_spent = True
                run_id = RunId(str(uuid4()))
            transient = outcome.type in {
                OneShotStopKind.provider_error,
                OneShotStopKind.model_decision_uncertain,
            }
            if isinstance(outcome, OneShotCompleted):
                result = cast(Mapping[str, str], outcome.result)
                for name, task in slots:
                    value = result[name].strip()
                    size = len(value.encode())
                    if size <= NODE_HARD_BYTES:
                        completed[task] = Node(
                            start=task.start, count=task.count, text=value
                        )
                    else:
                        feedback[task] = {
                            "measured_bytes": size,
                            "candidate": value,
                            "target_cut": clip_utf8(value, NODE_TARGET_BYTES),
                        }
            elif not transient:
                park = slots[0][1]
                break
            for _, task in slots:
                if transient:
                    failures[task] += 1
                if task not in completed and (
                    calls[task] >= COMPACTION_CALLS
                    or failures[task] >= COMPACTION_FAILURES
                ):
                    park = task
                    break
            if park is not None:
                break
            pending = tuple(task for task in pending if task not in completed)
            if transient:
                try:
                    await asyncio.wait_for(
                        cancellation.wait(), COMPACTION_RETRY_SECONDS
                    )
                    return False
                except TimeoutError:
                    pass
        self.owner.require_issuer(permit)
        async with self.owner.database.begin() as connection:
            latest = await connection.scalar(control_sequence)
            if cancellation.cancelled or latest != control:
                return False
            if park is not None:
                await self.memory.library.park_compaction(connection, park)
            else:
                await self.memory.library.complete_compaction(
                    connection,
                    batch,
                    tuple(completed[task] for task in batch.tasks),
                )
            if cancellation.cancelled:
                await connection.rollback()
                return False
        return park is None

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
