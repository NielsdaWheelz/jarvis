"""Serial reads and supporting references for an isolated memory run."""

from __future__ import annotations

from typing import Any, cast

from llm_agent_kernel import (
    CancellationToken,
    DispatchCompleted,
    IsolatedDispatchLineage,
    ToolDispatchDefect,
    ToolDispatchLineage,
)
from llm_tools import (
    BudgetState,
    ExecutionContext,
    ExecutorConfigurationDefect,
    FrozenToolPlan,
    ParsedJson,
    PositionConflictDefect,
    Principal,
    RecoveryRequired,
    Scope,
    ToolBinding,
    ToolEffect,
    ToolExecutor,
    TransientPositionRecorder,
    canonical_json_bytes,
)
from universal_memory import RecordReference, Reference
from universal_memory.tools import MEMORY_READ_IDS, MEMORY_VIEW_SPEC, MEMORY_ZOOM_SPEC
from universal_memory.types import ViewPage, ZoomResult

from jarvis.tool_results import NoTelemetry, completed_tool_result


class MemoryToolDispatcher:
    def __init__(self, *, cutoff: int, principal: Principal) -> None:
        self._cutoff = cutoff
        self._principal = principal
        self._recorder = TransientPositionRecorder()
        self._references: dict[Reference, None] = {}

    @property
    def references(self) -> tuple[Reference, ...]:
        return tuple(self._references)

    async def dispatch(
        self,
        *,
        binding: ToolBinding[Any, Any, Any],
        validated_input: object,
        plan: FrozenToolPlan,
        budgets: BudgetState,
        cancellation: CancellationToken,
        lineage: ToolDispatchLineage,
    ) -> DispatchCompleted:
        if not isinstance(lineage, IsolatedDispatchLineage):
            raise ToolDispatchDefect("memory reads require isolated invocation lineage")
        tool_id = binding.spec.id
        if tool_id not in MEMORY_READ_IDS or binding.spec.effect is not ToolEffect.Read:
            raise ToolDispatchDefect("memory dispatch requires a granted memory read")
        if plan.catalog_view.binding(tool_id) is not binding:
            raise ToolDispatchDefect("memory binding differs from its frozen plan")
        if not hasattr(validated_input, "model_dump"):
            raise ToolDispatchDefect("memory dispatch requires decoded input")
        value = cast(Any, validated_input).model_dump(mode="json")
        try:
            result = await ToolExecutor.execute(
                binding,
                ParsedJson(value),
                ExecutionContext(
                    plan=plan,
                    grant=plan.grant(tool_id),
                    catalog_view=plan.catalog_view,
                    position=lineage.position,
                    recorder=self._recorder,
                    effect_id=None,
                    budgets=budgets,
                    principal=self._principal,
                    scope=Scope(f"memory-through:{self._cutoff}"),
                    cancellation=cancellation,
                    telemetry=NoTelemetry(),
                ),
            )
        except (
            ExecutorConfigurationDefect,
            PositionConflictDefect,
            RecoveryRequired,
        ) as exc:
            raise ToolDispatchDefect("memory read dispatch failed") from exc
        if result["type"] == "Success":
            output = cast(dict[str, Any], result["value"])
            window = output.get("window")
            records = (
                window["records"] if window is not None else output.get("records", ())
            )
            for row in records:
                if "error" not in row:
                    reference = RecordReference.model_validate_json(
                        canonical_json_bytes(
                            {"kind": "record", "store": row["store"], "id": row["id"]}
                        )
                    )
                    self._references[reference] = None
            if tool_id in (MEMORY_VIEW_SPEC.id, MEMORY_ZOOM_SPEC.id):
                page_type = ViewPage if tool_id == MEMORY_VIEW_SPEC.id else ZoomResult
                page = page_type.model_validate_json(canonical_json_bytes(output))
                for node in page.nodes:
                    self._references[node.reference] = None
            else:
                page = None
            if isinstance(page, ViewPage):
                for exchange in page.recent:
                    for excerpt in (
                        exchange.preceding,
                        *exchange.owner,
                        exchange.following,
                    ):
                        if excerpt is not None:
                            for fragment in excerpt.fragments:
                                self._references[fragment.ref] = None
            if output.get("record") is not None:
                row = output["record"]
                reference = RecordReference.model_validate_json(
                    canonical_json_bytes(
                        {"kind": "record", "store": row["store"], "id": row["id"]}
                    )
                )
                self._references[reference] = None
        return completed_tool_result(result)


__all__ = ["MemoryToolDispatcher"]
