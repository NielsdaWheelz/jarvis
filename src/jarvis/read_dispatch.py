"""Automatic read dispatch with pre-execution Web secret rejection."""

from __future__ import annotations

import asyncio
from contextlib import nullcontext
from typing import TYPE_CHECKING, Any, cast

from llm_agent_kernel import (
    CancellationToken,
    DispatchCompleted,
    HostRef,
    NativeDispatchLineage,
    ToolDispatchDefect,
)
from llm_tools import (
    BudgetState,
    EffectId,
    ExecutionContext,
    ExecutorConfigurationDefect,
    FrozenToolPlan,
    ParsedJson,
    PositionConflictDefect,
    Principal,
    RecoveryRequired,
    ReplayPolicy,
    Scope,
    ToolBinding,
    ToolExecutor,
    ToolResult,
)

from jarvis._secrets import contains_secret
from jarvis.definitions import MAIN_READ_IDS
from jarvis.memory_contract import (
    MEMORY_READ_IDS,
    MEMORY_SAVE_NOTE_SPEC,
    MemoryError,
    MemoryToolFailure,
    SaveNoteInput,
)
from jarvis.memory_service import MemoryService
from jarvis.tool_results import NoTelemetry, completed_tool_result, host_rejected
from jarvis.workspace_host import WORKSPACE_READ_IDS, WorkspaceHost, bind_workspace_read
from jarvis.workspace_mcp import WorkspaceError

if TYPE_CHECKING:
    from jarvis.read_positions import PostgresReadRecorder

_INVALID_INPUT: ToolResult = {"type": "Failure", "error": {"type": "InvalidInput"}}


class ReadToolDispatcher:
    """Execute the frozen automatic reads through llm-tools."""

    def __init__(
        self,
        *,
        host_secrets: tuple[str, ...],
        recorder: PostgresReadRecorder,
        memory: MemoryService,
        cutoff: int | None,
        workspace: WorkspaceHost | None = None,
    ) -> None:
        self._host_secrets = tuple(value for value in host_secrets if value)
        self._recorder = recorder
        self._memory = memory
        self._memory_scope = Scope(
            "memory-unavailable" if cutoff is None else f"memory-through:{cutoff}"
        )
        self._workspace = workspace

    async def save_note(
        self,
        *,
        binding: ToolBinding[Any, Any, Any],
        validated_input: object,
        plan: FrozenToolPlan,
        budgets: BudgetState,
        cancellation: CancellationToken,
        lineage: NativeDispatchLineage,
    ) -> DispatchCompleted:
        if binding.replay_policy is not ReplayPolicy.ReDispatchable or not isinstance(
            validated_input, SaveNoteInput
        ):
            raise ToolDispatchDefect(
                "local save requires its exact native note contract"
            )
        arguments = validated_input.model_dump(mode="json")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + MEMORY_SAVE_NOTE_SPEC.limits.deadline_seconds
        try:
            async with asyncio.timeout_at(deadline):
                recovered = await self._recorder.recover_note_save(
                    lineage=lineage,
                    binding=binding,
                    plan=plan,
                    arguments=arguments,
                    memory=self._memory,
                    deadline=deadline,
                )
                await self.recover_budget(lineage=lineage, budgets=budgets)
            if loop.time() >= deadline:
                raise MemoryError("unavailable")
            if recovered is not None:
                return recovered

            class NoteBudget:
                def __getattr__(self, name: str) -> Any:
                    return getattr(budgets, name)

                @property
                def remaining_elapsed_seconds(self) -> float:
                    # A zero note allowance would make a retryable timeout terminal.
                    base = budgets.remaining_elapsed_seconds
                    remaining = deadline - loop.time()
                    if remaining <= 0 and (base is None or base > 0):
                        raise MemoryError("unavailable")
                    return remaining if base is None else min(base, remaining)

            result = await ToolExecutor.execute(
                binding,
                ParsedJson(arguments),
                ExecutionContext(
                    plan=plan,
                    grant=plan.grant(binding.spec.id),
                    catalog_view=plan.catalog_view,
                    position=lineage.position,
                    recorder=self._recorder,
                    effect_id=EffectId(str(lineage.position)),
                    budgets=cast(BudgetState, NoteBudget()),
                    principal=Principal("jarvis-owner"),
                    scope=self._memory_scope,
                    cancellation=cancellation,
                    telemetry=NoTelemetry(),
                ),
            )
        except (MemoryError, RecoveryRequired, TimeoutError) as exc:
            if isinstance(exc, MemoryError) and exc.code != "unavailable":
                raise
            return completed_tool_result(
                {
                    "type": "Failure",
                    "error": MemoryToolFailure(code="unavailable").model_dump(
                        mode="json"
                    ),
                }
            )
        return completed_tool_result(result)

    async def recover_budget(
        self, *, lineage: NativeDispatchLineage, budgets: BudgetState
    ) -> None:
        await self._recorder.recover_budget(lineage=lineage, budgets=budgets)

    async def dispatch(
        self,
        *,
        binding: ToolBinding[Any, Any, Any],
        validated_input: object,
        plan: FrozenToolPlan,
        budgets: BudgetState,
        cancellation: CancellationToken,
        lineage: NativeDispatchLineage,
    ) -> DispatchCompleted:
        tool_id = binding.spec.id
        if tool_id not in MAIN_READ_IDS:
            raise ToolDispatchDefect(
                "dispatcher received authority outside automatic reads"
            )
        if not hasattr(validated_input, "model_dump"):
            raise ToolDispatchDefect("kernel supplied an invalid decoded tool input")
        value = cast("Any", validated_input).model_dump(mode="json")
        if str(tool_id).startswith("web.") and contains_secret(
            value, self._host_secrets
        ):
            return completed_tool_result(dict(_INVALID_INPUT))
        position = lineage.position
        try:
            access = None
            if tool_id in WORKSPACE_READ_IDS:
                if self._workspace is None:
                    return host_rejected("workspace_read_not_authorized")
                access = await self._workspace.read_access(lineage, str(tool_id), value)
            with bind_workspace_read(access) if access is not None else nullcontext():
                recorded = await self._recorder.recover_native_read(
                    lineage=lineage, binding=binding, plan=plan, arguments=value
                )
                if recorded is not None:
                    return recorded
                await self.recover_budget(lineage=lineage, budgets=budgets)
                result = await ToolExecutor.execute(
                    binding,
                    ParsedJson(value),
                    ExecutionContext(
                        plan=plan,
                        grant=plan.grant(tool_id),
                        catalog_view=plan.catalog_view,
                        position=position,
                        recorder=self._recorder,
                        effect_id=None,
                        budgets=budgets,
                        principal=Principal("jarvis-owner"),
                        scope=self._memory_scope
                        if tool_id in MEMORY_READ_IDS
                        else Scope("automatic-read"),
                        cancellation=cancellation,
                        telemetry=NoTelemetry(),
                    ),
                )
                if access is not None:
                    await access.require_current(None)
                    return completed_tool_result(result, HostRef(str(position)))
        except WorkspaceError as exc:
            return host_rejected(exc.kind)
        except (
            ExecutorConfigurationDefect,
            PositionConflictDefect,
            RecoveryRequired,
        ) as exc:
            raise ToolDispatchDefect("automatic read dispatch failed") from exc
        return completed_tool_result(result)


__all__ = ["ReadToolDispatcher"]
