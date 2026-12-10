"""Frozen action authority at issue and restore, including opaque retired bindings."""

from __future__ import annotations

from types import MappingProxyType
from typing import Annotated, Literal, cast
from uuid import UUID

from llm_tools import (
    ReplayPolicy,
    ToolEffect,
    ToolId,
    canonical_json_bytes,
    raw_input_digest,
)
from llm_tools.execution import ParsedJson
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from jarvis.agent_tools import (
    AGENT_DELEGATE_ID,
    AGENT_WRITE_IDS,
    AgentPlacement,
    AgentWriteTarget,
)
from jarvis.workspace_write_models import FrozenWorkspaceWrite
from jarvis.write_tools import (
    GMAIL_CREATE_DRAFT_SPEC,
    RETIRED_DRAFT_WRITE_IDS,
    WORKSPACE_IMPLEMENTATION,
    WORKSPACE_MAIL_SNAPSHOT_IMPLEMENTATION,
    WORKSPACE_WRITE_IMPLEMENTATION,
    WRITE_TOOL_IDS,
    workspace_implementation,
)

ACTION_MAX_ATTEMPTS = 2
_MAX_CONTRACT_TEXT = 256
RETIRED_WORKER_REVISIONS = MappingProxyType(
    {
        "agent": tuple(f"jarvis-agent-control-v{n}" for n in (*range(1, 14), 17)),
        "codex": ("jarvis-codex-control-v1", "jarvis-codex-control-v2"),
    }
)
RETIRED_DELEGATION_REVISIONS = (
    "jarvis-agent-control-v14",
    "jarvis-agent-control-v15",
    "jarvis-agent-control-v16",
)
RETIRED_CONTROL_V14 = frozenset(
    {"agent.send", "agent.start", "agent.stop", "agent.stop_assignment"}
)
_RETIRED_ATTACHMENT_WRITES = {"attachment.retain", "attachment.delete"}
_RETIRED_WORKSPACE_REVISIONS = {
    tool: {f"jarvis-{tool.replace('.', '-')}-v{i}" for i in range(1, last + 1)}
    for tool, last in (
        ("gmail.create_draft", 2),
        ("gmail.update_draft", 2),
        ("gmail.send_draft", 3),
        ("calendar.create_event", 4),
        ("calendar.update_event", 4),
        ("calendar.delete_event", 2),
    )
}
_RETIRED_WORKSPACE_REVISIONS[GMAIL_CREATE_DRAFT_SPEC.id].update(
    (WORKSPACE_IMPLEMENTATION, WORKSPACE_MAIL_SNAPSHOT_IMPLEMENTATION)
)


# These issued actions still carry a typed frozen effect. Recovery can settle
# their recorded position locally, but no current binding can dispatch them.
_RETIRED_FROZEN_TOOLS = frozenset(
    {
        "calendar.create_event",
        "calendar.update_event",
        "calendar.delete_event",
        "drive.create",
        "drive.copy",
        "drive.revise",
        "docs.update",
    }
)
for _tool in _RETIRED_FROZEN_TOOLS:
    _RETIRED_WORKSPACE_REVISIONS.setdefault(_tool, set()).add(WORKSPACE_IMPLEMENTATION)

for _tool in RETIRED_DRAFT_WRITE_IDS:
    _RETIRED_WORKSPACE_REVISIONS[_tool] = {WORKSPACE_IMPLEMENTATION}

for _tool in WRITE_TOOL_IDS:
    if workspace_implementation(_tool) == WORKSPACE_WRITE_IMPLEMENTATION:
        _RETIRED_WORKSPACE_REVISIONS.setdefault(_tool, set()).add(
            WORKSPACE_IMPLEMENTATION
        )

_RETIRED_WORK_REVISIONS = {
    "work." + operation: {f"jarvis-work-{operation}-v2", f"jarvis-work-{operation}-v3"}
    for operation in ("create", "update", "delete")
}

ARCHIVED_RESULT_TOOLS = (
    frozenset(_RETIRED_WORKSPACE_REVISIONS) | _RETIRED_ATTACHMENT_WRITES
)


class _ExecutionEnvelope(BaseModel):
    """common immutable evidence, without interpreting a retired target."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    tool_contract_revision: Annotated[str, Field(min_length=1, max_length=256)]
    implementation_revision: Annotated[str, Field(min_length=1, max_length=256)]
    policy_revision: Annotated[str, Field(min_length=1, max_length=256)]
    plan_revision: Annotated[str, Field(min_length=1, max_length=256)]
    tool_effect: Literal[ToolEffect.Write]
    replay_policy: Literal[ReplayPolicy.ReDispatchable, ReplayPolicy.BilledOnce]
    input_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    max_attempts: Literal[1, 2]
    claim_id: Annotated[str, Field(min_length=1, max_length=256)]
    through_checkpoint: Annotated[str, Field(min_length=1, max_length=36)]
    model_step_ordinal: Annotated[int, Field(ge=1)]
    input_message_ids: Annotated[tuple[str, ...], Field(min_length=1)]

    @field_validator(
        "tool_contract_revision",
        "implementation_revision",
        "policy_revision",
        "plan_revision",
        "claim_id",
    )
    @classmethod
    def canonical_text(cls, value: str) -> str:
        if value != value.strip():
            raise ValueError("execution-contract text must be canonical")
        if len(value.encode("utf-8")) > _MAX_CONTRACT_TEXT:
            raise ValueError("execution-contract text exceeds its UTF-8 bound")
        return value

    @field_validator("through_checkpoint")
    @classmethod
    def canonical_checkpoint(cls, value: str) -> str:
        return _canonical_uuid(value, "through checkpoint")

    @field_validator("input_message_ids")
    @classmethod
    def canonical_ids(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        canonical = tuple(_canonical_uuid(value, "message") for value in values)
        if len(canonical) != len(set(canonical)):
            raise ValueError("execution-contract message IDs must be unique")
        return canonical

    @model_validator(mode="after")
    def consistent_lineage(self) -> _ExecutionEnvelope:
        expected_attempts = (
            1 if self.replay_policy is ReplayPolicy.BilledOnce else ACTION_MAX_ATTEMPTS
        )
        if self.max_attempts != expected_attempts:
            raise ValueError("action attempt ceiling disagrees with its replay policy")
        if self.through_checkpoint != self.input_message_ids[-1]:
            raise ValueError("through checkpoint must be the final admitted input")
        return self

    def check_action(
        self,
        tool_name: ToolId,
        arguments: dict[str, object],
        origin_message_id: UUID,
        *,
        stored: bool = False,
    ) -> None:
        ToolId(str(tool_name))
        if not stored and not isinstance(self, ExecutionContract):
            raise ValueError("archived action has no execution authority")
        if self.tool_effect is not ToolEffect.Write:
            raise ValueError("actions require the Write effect")
        if not stored and (
            (tool_name in AGENT_WRITE_IDS and tool_name != AGENT_DELEGATE_ID)
            or tool_name in WRITE_TOOL_IDS
        ) != (self.replay_policy is ReplayPolicy.BilledOnce):
            raise ValueError("write action replay policy differs from its tool family")
        if raw_input_digest(ParsedJson(arguments)) != self.input_digest:
            raise ValueError("execution contract has a different input digest")
        if str(origin_message_id) not in self.input_message_ids:
            raise ValueError("origin request must be delivered in this attempt")
        if isinstance(self, ExecutionContract):
            frozen_tool = tool_name in WRITE_TOOL_IDS or (
                stored
                and tool_name in _RETIRED_FROZEN_TOOLS
                and self.implementation_revision == WORKSPACE_WRITE_IMPLEMENTATION
            )
            if frozen_tool != (self.workspace is not None):
                raise ValueError("workspace write requires its exact frozen effect")
            if self.workspace is not None and (
                self.workspace.tool != tool_name
                or self.implementation_revision != workspace_implementation(tool_name)
            ):
                raise ValueError("workspace effect differs from its binding")
            if self.workspace is None and (
                self.workspace_prepare_seconds
                or self.workspace_prepare_attempts
                or self.workspace_prepare_human_elapsed
                or self.workspace_prepare_consent_rounds
            ):
                raise ValueError("only workspace actions have a preparation budget")
        if not stored and arguments.get("request_ref") != str(origin_message_id):
            raise ValueError("origin request differs from the exact ActionRequest")

    def as_json(self) -> dict[str, object]:
        return cast(dict[str, object], self.model_dump(mode="json", exclude_unset=True))


class ExecutionContract(_ExecutionEnvelope):
    """current execution authority always has the current target schema."""

    schema_version: Literal["jarvis.action.v2"]
    agent_target: AgentWriteTarget | None = None
    agent_placement: AgentPlacement | None = None
    workspace: FrozenWorkspaceWrite | None = None
    workspace_prepare_attempts: Annotated[int, Field(ge=0)] = 0
    workspace_prepare_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0
    workspace_prepare_human_elapsed: Annotated[
        float, Field(ge=0, le=120, allow_inf_nan=False)
    ] = 0.0
    workspace_prepare_consent_rounds: Annotated[int, Field(ge=0, le=3)] = 0

    def as_json(self) -> dict[str, object]:
        value = cast(dict[str, object], self.model_dump(mode="json"))
        if self.agent_placement is None:
            del value["agent_placement"]
        if self.workspace is None:
            del value["workspace"]
            del value["workspace_prepare_attempts"]
            del value["workspace_prepare_seconds"]
        # Only a historical contract carries a human wait.
        for key in (
            "workspace_prepare_human_elapsed",
            "workspace_prepare_consent_rounds",
        ):
            if key not in self.model_fields_set:
                del value[key]
        return value


class _ArchivedExecutionContract(_ExecutionEnvelope):
    model_config = ConfigDict(extra="allow", frozen=True, hide_input_in_errors=True)


type ActionContract = ExecutionContract | _ArchivedExecutionContract


def retired_worker_revision(tool: str, revision: str) -> bool:
    if tool == "agent.answer" and revision == "jarvis-agent-control-v19":
        return True
    if (tool == AGENT_DELEGATE_ID and revision in RETIRED_DELEGATION_REVISIONS) or (
        tool in RETIRED_CONTROL_V14 and revision == "jarvis-agent-control-v14"
    ):
        return True
    family, separator, _ = tool.partition(".")
    return bool(separator) and revision in RETIRED_WORKER_REVISIONS.get(family, ())


def read_contract(value: object, tool: str) -> ActionContract:
    if not isinstance(value, dict):
        raise ValueError("stored execution contract must be an object")
    fields = cast(dict[str, object], value)
    # Opaque archived fields must still be representable as canonical JSON.
    canonical_json_bytes(fields)
    revision = fields.get("implementation_revision")
    if not isinstance(revision, str):
        raise ValueError("stored action lacks its implementation revision")
    if (
        fields.get("schema_version") is None
        or tool in _RETIRED_ATTACHMENT_WRITES
        or retired_worker_revision(tool, revision)
        or revision in _RETIRED_WORKSPACE_REVISIONS.get(tool, ())
        or revision in _RETIRED_WORK_REVISIONS.get(tool, ())
    ):
        return _ArchivedExecutionContract.model_validate(fields)
    return ExecutionContract.model_validate(fields)


def _canonical_uuid(value: str, name: str) -> str:
    try:
        canonical = str(UUID(value))
    except (AttributeError, ValueError) as exc:
        raise ValueError(f"{name} ID must be a canonical UUID") from exc
    if value != canonical:
        raise ValueError(f"{name} ID must be a canonical UUID")
    return canonical
