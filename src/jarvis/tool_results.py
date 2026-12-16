"""Jarvis model replies retain the original result and stable host reference."""

from llm_agent_kernel import DispatchCompleted, HostRef
from llm_tools import (
    PromptSection,
    PromptSectionKind,
    PromptText,
    ToolResult,
    canonical_json_bytes,
)


class NoTelemetry:
    def event(self, name: str, attributes: dict[str, object]) -> None:
        del name, attributes


def memory_view_section(value: str) -> PromptSection:
    return PromptSection(
        PromptSectionKind("historical_memory_view"), (), PromptText(value)
    )


def host_rejected(code: str, reference: HostRef | None = None) -> DispatchCompleted:
    """Host admission failures occupy no executor position."""
    return completed_tool_result(
        {"type": "Failure", "error": {"type": "HostRejected", "code": code}}, reference
    )


def completed_tool_result(
    result: ToolResult, host_ref: HostRef | None = None
) -> DispatchCompleted:
    model_value = (
        result
        if host_ref is None
        else {"type": "tool_result", "host_ref": str(host_ref), "result": result}
    )
    return DispatchCompleted(
        result, canonical_json_bytes(model_value).decode(), host_ref
    )
