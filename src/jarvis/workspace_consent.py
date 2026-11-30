"""The owner's Google approval round and its durable decisions."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4, uuid5

from sqlalchemy import insert

from jarvis.db import message
from jarvis.ownership import Database, lock_conversation
from jarvis.workspace_mcp import Product, WorkspaceError, WorkspaceRequest

MAX_CONSENT_ROUNDS = 3


@dataclass(slots=True)
class _Round:
    id: UUID
    request: WorkspaceRequest
    invocation: str
    account: str
    number: int
    prompt: str
    choices: tuple[tuple[str, str], ...]
    expires_at: datetime
    deadline: float
    answer: asyncio.Future[str | None]
    phase: Literal["presenting", "offered", "claimed", "invalid"] = "presenting"

    def display(self) -> dict[str, object]:
        return {
            "id": str(self.id),
            "product": self.request.product,
            "operation": self.request.operation,
            "account": self.account,
            "endpoint": "v1",
            "prompt": self.prompt,
            "choices": [
                {"value": value, "label": label} for value, label in self.choices
            ],
            "expires_at": self.expires_at.isoformat(),
        }

    def trace(
        self,
        stage: Literal["presented", "choice", "cancelled", "expired", "interrupted"],
    ) -> dict[str, object]:
        return {
            "stage": stage,
            "invocation_id": self.invocation,
            "round": self.number,
            "grant_id": str(self.request.grant_id),
            "product": self.request.product,
            "operation": self.request.operation,
            "approval_id": str(self.id),
            "target_key": self.request.target_key,
        }


class WorkspaceApprovals:
    """One visible challenge. Only the authenticated host invokes respond."""

    def __init__(self, *, audit: Callable[[dict[str, object]], Awaitable[None]]):
        self._audit = audit
        self._round: _Round | None = None
        self._expired: UUID | None = None
        self._closed = False

    @classmethod
    def for_owner(cls, database: Database, scope: str) -> WorkspaceApprovals:
        async def audit(trace: dict[str, object]) -> None:
            stage = trace["stage"]
            key = f"workspace_consent:{trace['approval_id']}:{stage}"
            async with database.begin() as conn:
                await lock_conversation(conn, scope)
                now = datetime.now(UTC)
                await conn.execute(
                    insert(message).values(
                        id=uuid5(UUID(str(trace["invocation_id"])), key),
                        role="host",
                        text=f"google approval {stage} for {trace['operation']}.",
                        source="workspace_consent",
                        source_conversation_id=scope,
                        source_message_id=key,
                        created_at=now,
                        processed_at=now,
                        trace=trace,
                    )
                )

        return cls(audit=audit)

    def pending(self, invocation_id: str | None = None) -> dict[str, object] | None:
        current = self._round
        if (
            current is None
            or (invocation_id is not None and current.invocation != invocation_id)
            or current.phase != "offered"
            or asyncio.get_running_loop().time() >= current.deadline
        ):
            return None
        return current.display()

    async def respond(self, id: UUID, choice: str | None, actor: str) -> int:
        current = self._round
        if current is None or current.id != id:
            return 410 if id == self._expired else 409
        if asyncio.get_running_loop().time() >= current.deadline:
            return 410
        if (
            not actor
            or current.phase != "offered"
            or (choice is not None and choice not in dict(current.choices))
        ):
            return 409
        current.phase = "claimed"  # no await between checking and taking the round
        trace = current.trace("cancelled" if choice is None else "choice")
        trace.update(actor=actor, choice=choice)
        try:
            await self._audit(trace)
        except BaseException:
            self.invalidate(current.request.grant_id)
            raise
        if asyncio.get_running_loop().time() >= current.deadline:
            return 410
        if current.answer.done() or self._round is not current:
            return 409
        current.answer.set_result(choice)
        return 204

    def invalidate(
        self, grant_id: UUID, products: frozenset[Product] | None = None
    ) -> None:
        current = self._round
        if (
            current is not None
            and current.request.grant_id == grant_id
            and (products is None or current.request.product in products)
        ):
            current.phase = "invalid"
            current.answer.cancel()

    def interrupt(self) -> None:
        if self._round is not None:
            self.invalidate(self._round.request.grant_id)

    async def close(self) -> None:
        self._closed = True
        self.interrupt()

    async def ask(
        self,
        *,
        prompt: str,
        choices: tuple[tuple[str, str], ...],
        account: str,
        request: WorkspaceRequest,
        invocation: str,
        number: int,
        remaining: float,
    ) -> str | None:
        if self._closed:
            raise WorkspaceError("cancelled")
        if self._round is not None:
            raise WorkspaceError("approval_busy")
        if remaining <= 0 or number > MAX_CONSENT_ROUNDS:
            raise WorkspaceError("consent_expired")
        loop = asyncio.get_running_loop()
        started = loop.time()
        current = _Round(
            uuid4(),
            request,
            invocation,
            account,
            number,
            prompt,
            choices,
            datetime.now(UTC) + timedelta(seconds=remaining),
            started + remaining,
            loop.create_future(),
        )
        self._round = current
        try:
            async with asyncio.timeout_at(current.deadline):
                await self._audit(current.trace("presented"))
                if current.phase == "invalid":
                    raise WorkspaceError("cancelled")
                current.phase = "offered"
                return await current.answer
        except TimeoutError:
            self._expired = current.id
            await self._audit(current.trace("expired"))
            raise WorkspaceError("consent_expired") from None
        except asyncio.CancelledError:
            await self._audit(current.trace("interrupted"))
            if current.phase == "invalid":
                raise WorkspaceError("cancelled") from None
            raise
        finally:
            self._round = None
