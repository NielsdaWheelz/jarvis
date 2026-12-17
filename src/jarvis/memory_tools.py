"""Bindings for the main plan's memory tools."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from llm_tools import (
    Available,
    DeclaredToolFailure,
    ExecutionContext,
    HandlerSuccess,
    PolicyEpoch,
    PromptDocument,
    ReplayPolicy,
    ToolBinding,
    ToolEffect,
    ToolFamily,
    ToolId,
    ToolLimits,
    ToolSpec,
    canonical_json_bytes,
)

from jarvis.memory_contract import (
    Closed,
    MemoryError,
    MemoryToolFailure,
    NoteReceipt,
    OpenInput,
    OpenResult,
    SearchInput,
    SearchResult,
    ViewInput,
    ViewResult,
    ZoomInput,
    ZoomResult,
)

if TYPE_CHECKING:
    from jarvis.memory_service import MemoryReadInput, MemoryReadResult, MemoryService


class SaveNoteInput(Closed):
    text: str


MEMORY_VIEW_SPEC = ToolSpec(
    ToolId("memory.view"),
    "Read root topics, recent exchanges and archive backlog.",
    PromptDocument(
        "The host opens this once per turn. Coverage cannot prove freshness."
    ),
    ViewInput,
    ViewResult,
    MemoryToolFailure,
    ToolEffect.Read,
    ToolLimits(4_096, 65_536, 0, 10.0),
)
MEMORY_ZOOM_SPEC = ToolSpec(
    ToolId("memory.zoom"),
    "Explore a topic or episode.",
    PromptDocument(
        "Use topic_id for children or episodes, episode_id for event previews. "
        "Set the unused selector to null. Start offset at 0 and follow next_offset."
    ),
    ZoomInput,
    ZoomResult,
    MemoryToolFailure,
    ToolEffect.Read,
    # The tool encoder fills omitted_bytes on every topic or episode.
    ToolLimits(4_096, 81_920, 0, 10.0),
)
MEMORY_SEARCH_SPEC = ToolSpec(
    ToolId("memory.search"),
    "Run one read-only SQLite SELECT.",
    PromptDocument(
        "Use record_fts for text and episode_fts for summaries. "
        "cast 64-bit integers outside ±(2^53-1) as text."
    ),
    SearchInput,
    SearchResult,
    MemoryToolFailure,
    ToolEffect.Read,
    ToolLimits(6 * 16_384 + 128, 65_536, 0, 10.0),
)
MEMORY_OPEN_SPEC = ToolSpec(
    ToolId("memory.open"),
    "Read originals or neighboring speech.",
    PromptDocument(
        "Choose ids (1-20 record UUIDs), event (any part id or event_ref), episode_id "
        "or around (record id for two spoken neighbors each way). Set others to null. "
        "Start offset at 0 and follow next_offset until null. Preserve omissions."
    ),
    OpenInput,
    OpenResult,
    MemoryToolFailure,
    ToolEffect.Read,
    ToolLimits(4_096, 65_536, 0, 10.0),
)
MEMORY_SAVE_NOTE_SPEC = ToolSpec(
    ToolId("memory.save_note"),
    "Save durable knowledge to shared memory.",
    PromptDocument(
        "Supply text only, up to 8000 UTF-8 bytes. Distinguish observation, inference "
        "and owner decision. Retain reasons and uncertainty. Omit secrets, hidden "
        "reasoning and re-saved recall. The host owns retry identity. A missing "
        "receipt leaves the outcome unknown. Report success only on receipt."
    ),
    SaveNoteInput,
    NoteReceipt,
    MemoryToolFailure,
    ToolEffect.Write,
    ToolLimits(6 * 8000 + 128, 65_536, 0, 10.0),
)
MEMORY_READ_SPECS = (
    MEMORY_VIEW_SPEC,
    MEMORY_ZOOM_SPEC,
    MEMORY_SEARCH_SPEC,
    MEMORY_OPEN_SPEC,
)
MEMORY_READ_IDS = tuple(spec.id for spec in MEMORY_READ_SPECS)


def memory_family(service: MemoryService) -> ToolFamily:
    async def read(
        value: MemoryReadInput, context: ExecutionContext
    ) -> HandlerSuccess[MemoryReadResult]:
        try:
            result = await service.read(value)
        except MemoryError as exc:
            raise DeclaredToolFailure(
                MemoryToolFailure(code=exc.code), actual_attempts=0
            ) from None
        try:
            canonical_json_bytes(result.model_dump(mode="json"))
        except ValueError:
            raise DeclaredToolFailure(
                MemoryToolFailure(code="invalid_input"), actual_attempts=0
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
            if exc.code in {"unavailable", "timeout"}:
                raise
            raise DeclaredToolFailure(
                MemoryToolFailure(code=exc.code), actual_attempts=0
            ) from None
        return HandlerSuccess(receipt, actual_attempts=0)

    bindings: list[ToolBinding[Any, Any, Any]] = [
        ToolBinding(
            spec=spec,
            execute=Available(read),
            replay_policy=ReplayPolicy.ReDispatchable,
            implementation_revision="jarvis-memory-read-v2",
            policy_epoch=PolicyEpoch("jarvis-memory-client-v2"),
            policy_inputs={"authority": "historical-evidence-only"},
        )
        for spec in MEMORY_READ_SPECS
    ]
    bindings.append(
        ToolBinding(
            spec=MEMORY_SAVE_NOTE_SPEC,
            execute=Available(save),
            replay_policy=ReplayPolicy.ReDispatchable,
            implementation_revision="jarvis-memory-save-note-v4",
            policy_epoch=PolicyEpoch("jarvis-memory-client-v2"),
            policy_inputs={
                "identity": "native-invocation-position",
                "recovery": "submission-id-and-text-sha256",
            },
        )
    )
    return ToolFamily(
        "memory", (*MEMORY_READ_SPECS, MEMORY_SAVE_NOTE_SPEC), tuple(bindings)
    )
