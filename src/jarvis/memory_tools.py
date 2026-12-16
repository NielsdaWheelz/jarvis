"""Bindings for the main plan's memory tools."""

from typing import Any

from llm_tools import (
    Available,
    DeclaredToolFailure,
    ExecutionContext,
    HandlerSuccess,
    PolicyEpoch,
    ReplayPolicy,
    ToolBinding,
    ToolFamily,
)

from jarvis.memory_contract import (
    MEMORY_READ_SPECS,
    MEMORY_SAVE_NOTE_SPEC,
    MemoryError,
    MemoryToolFailure,
    NoteReceipt,
    SaveNoteInput,
)
from jarvis.memory_service import MemoryReadInput, MemoryReadResult, MemoryService


def memory_family(service: MemoryService) -> ToolFamily:
    async def read(
        value: MemoryReadInput, context: ExecutionContext
    ) -> HandlerSuccess[MemoryReadResult]:
        try:
            if context.scope == "memory-unavailable":
                raise MemoryError("unavailable")
            cutoff = int(context.scope.removeprefix("memory-through:"))
            result = await service.read(value, cutoff=cutoff)
        except MemoryError as exc:
            raise DeclaredToolFailure(
                MemoryToolFailure.model_validate({"code": exc.code}), actual_attempts=0
            ) from None
        return HandlerSuccess(result, actual_attempts=0)

    async def save(
        value: SaveNoteInput, context: ExecutionContext
    ) -> HandlerSuccess[NoteReceipt]:
        if str(context.effect_id) != str(
            context.position
        ) or not context.position.startswith("native-invocation:"):
            raise RuntimeError("a main note save requires its original native position")
        try:
            receipt = await service.save_main_note(value.text, str(context.position))
        except MemoryError as exc:
            if exc.code == "unavailable":
                raise
            raise DeclaredToolFailure(
                MemoryToolFailure.model_validate({"code": exc.code}), actual_attempts=0
            ) from None
        return HandlerSuccess(receipt, actual_attempts=0)

    bindings: list[ToolBinding[Any, Any, Any]] = [
        ToolBinding(
            spec=spec,
            execute=Available(read),
            replay_policy=ReplayPolicy.ReDispatchable,
            implementation_revision="jarvis-memory-read-v1",
            policy_epoch=PolicyEpoch("jarvis-memory-client-v1"),
            policy_inputs={
                "authority": "historical-evidence-only",
                "cutoff": "immutable-run-scope",
            },
        )
        for spec in MEMORY_READ_SPECS
    ]
    bindings.append(
        ToolBinding(
            spec=MEMORY_SAVE_NOTE_SPEC,
            execute=Available(save),
            replay_policy=ReplayPolicy.ReDispatchable,
            implementation_revision="jarvis-memory-save-note-v3",
            policy_epoch=PolicyEpoch("jarvis-memory-client-v1"),
            policy_inputs={
                "identity": "native-invocation-position",
                "recovery": "submission-id-and-text-sha256",
            },
        )
    )
    return ToolFamily(
        "memory", (*MEMORY_READ_SPECS, MEMORY_SAVE_NOTE_SPEC), tuple(bindings)
    )
