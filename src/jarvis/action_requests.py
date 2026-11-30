"""Write input identity; one schema and binding through publication and execution."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from typing import Annotated, Any

from llm_tools import (
    Available,
    ExecutionContext,
    HandlerSuccess,
    PolicyEpoch,
    PromptDocument,
    ReplayPolicy,
    ToolBinding,
    ToolEffect,
    ToolId,
    ToolLimits,
    ToolSpec,
)
from pydantic import BaseModel, ConfigDict, Field

CanonicalUuid = Annotated[
    str,
    Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
]


class ActionRequest[InputT: BaseModel](BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    request_ref: CanonicalUuid
    existing_action_ref: CanonicalUuid | None
    arguments: InputT


def request_spec[I: BaseModel, S, E](
    *,
    id: ToolId,
    summary: str,
    documentation: PromptDocument,
    input_type: type[I],
    success_type: type[S],
    error_type: type[E],
    effect: ToolEffect,
    limits: ToolLimits,
) -> ToolSpec[Any, S, E]:
    """Declare the accepted input directly. Only durable actions carry a request."""
    public_input: type[Any] = input_type
    if effect is ToolEffect.Write:
        public_input = ActionRequest[input_type]
        documentation = PromptDocument(
            documentation.text
            + "\nrequest_ref names a delivered live owner or host request. "
            "existing_action_ref is null for a new invocation, even when its "
            "arguments equal earlier work. use an explicit recorded action "
            "reference to recover its original result or pending status within "
            "the same causal component. arguments is the exact operation input."
        )
        limits = replace(limits, max_input_bytes=limits.max_input_bytes + 256)
    return ToolSpec(
        id,
        summary,
        documentation,
        public_input,
        success_type,
        error_type,
        effect,
        limits,
    )


def request_binding[I, S, E](
    *,
    spec: ToolSpec[I, S, E],
    handler: Callable[[Any, ExecutionContext], Awaitable[HandlerSuccess[S]]],
    replay_policy: ReplayPolicy,
    implementation_revision: str,
    policy_epoch: PolicyEpoch,
    policy_inputs: Mapping[str, object],
) -> ToolBinding[I, S, E]:
    """Dispatch a bound operation under its declared request authority."""
    if spec.effect is ToolEffect.Write:

        async def execute(
            value: ActionRequest[Any], context: ExecutionContext
        ) -> HandlerSuccess[S]:
            return await handler(value.arguments, context)

        callback = execute
        policy_inputs = {
            **policy_inputs,
            "action_authority": "jarvis.action.v2",
            "action_request_revision": "jarvis-action-request.v2",
        }
    else:
        callback = handler
    return ToolBinding(
        spec,
        Available(callback),
        replay_policy,
        implementation_revision,
        policy_epoch,
        policy_inputs,
    )
