"""Unary Connect JSON on skid-hub's Jarvis-only socket."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

import httpx
from llm_tools import DeclaredToolFailure, ExecutionContext, HandlerSuccess

from jarvis.agent_tools import (
    AgentDelegateInput,
    AgentDelegateReceipt,
    AgentListInput,
    AgentListResult,
    AgentUnavailable,
)
from jarvis.delegation import Delegations

if TYPE_CHECKING:
    from jarvis.actions import ActionStore

SKID_SOCKET = "/run/skid/jarvis/sock"


class AgentController:
    def __init__(self, *, actions: ActionStore, source_conversation_id: str) -> None:
        self._actions = actions
        self.delegations = Delegations(self, actions, source_conversation_id)

    async def call(self, method: str, **fields: str) -> dict[str, Any]:
        async with httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(uds=SKID_SOCKET),
            timeout=35,
        ) as client:
            response = await client.post(
                f"http://localhost/skid.v1.SkidService/{method}", json=fields
            )
            return response.raise_for_status().json()

    async def list(
        self, value: AgentListInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentListResult]:
        try:
            snapshot = await self.call("GetSnapshot")
        except httpx.HTTPError as exc:
            raise DeclaredToolFailure(AgentUnavailable(), actual_attempts=1) from exc
        return HandlerSuccess(
            AgentListResult.model_validate(snapshot), actual_attempts=1
        )

    async def delegate(
        self, value: AgentDelegateInput, context: ExecutionContext
    ) -> HandlerSuccess[AgentDelegateReceipt]:
        if context.effect_id is None or context.position != context.effect_id:
            raise RuntimeError("agent Write requires its durable action position")
        receipt = await self._actions.register_delegation(UUID(str(context.effect_id)))
        self.delegations.notify_changed()
        return HandlerSuccess(receipt, actual_attempts=0)
