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


class ActionRequest[InputT: BaseModel](BaseModel, frozen=True):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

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
    limits: ToolLimits,
) -> ToolSpec[ActionRequest[I], S, E]:
    """Declare a durable action with its exact operation input."""
    return ToolSpec(
        id=id,
        summary=summary,
        documentation=PromptDocument(
            documentation.text
            + "\nrequest_ref names a delivered live owner or host request. "
            "existing_action_ref is null for a new invocation, even when its "
            "arguments equal earlier work. use an explicit recorded action "
            "reference to recover its original result or pending status within "
            "the same causal component. arguments is the exact operation input."
        ),
        input_type=ActionRequest[input_type],
        success_type=success_type,
        error_type=error_type,
        effect=ToolEffect.Write,
        limits=replace(limits, max_input_bytes=limits.max_input_bytes + 256),
    )


def request_binding[I: BaseModel, S, E](
    *,
    handler: Callable[[I, ExecutionContext], Awaitable[HandlerSuccess[S]]],
    spec: ToolSpec[I | ActionRequest[I], S, E],
    replay_policy: ReplayPolicy,
    implementation_revision: str,
    policy_epoch: PolicyEpoch,
    policy_inputs: Mapping[str, object],
) -> ToolBinding[Any, S, E]:
    """Dispatch a bound operation under its declared request authority."""
    if spec.effect is ToolEffect.Write:

        async def execute(
            value: ActionRequest[I], context: ExecutionContext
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
