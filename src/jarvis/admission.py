"""Current deployment authority and exact frozen tool-budget construction."""

from __future__ import annotations

from uuid import UUID, uuid4

from llm_agent_kernel import NativeDefect, OwnerPermit, OwnerToken
from llm_tools import BudgetState, FrozenToolPlan, RunBudgetState
from sqlalchemy import ScalarSelect, select, text
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.db import native_attempt, native_invocation, native_tool_admission_open
from jarvis.ownership import Database, DeploymentOwnershipDefect


class AdmissionClosed(NativeDefect):
    """The owner stopped admission or the original native attempt has ended."""


async def lock_tool_attempt(
    connection: AsyncConnection, attempt_id: UUID | ScalarSelect[UUID]
) -> tuple[UUID, bool]:
    """Read tool eligibility under the attempt lock, after the conversation lock."""
    result = await connection.execute(
        select(native_attempt.c.id, native_tool_admission_open)
        .where(native_attempt.c.id == attempt_id)
        .with_for_update()
    )
    return result.tuples().one()


class JarvisOwner:
    def __init__(
        self, database: Database, scope_id: str, *, nexus_account_id: str | None = None
    ) -> None:
        self.nexus_account_id = nexus_account_id
        self.database = database
        self.scope_id = scope_id
        self.token = OwnerToken(str(uuid4()))

    def permit(
        self, operation_id: str, parent_invocation_id: str | None = None
    ) -> OwnerPermit:
        return OwnerPermit(
            self.scope_id, self.token, operation_id, parent_invocation_id
        )

    def require_issuer(self, permit: OwnerPermit) -> None:
        """Check the permit belongs to this deployment and scope."""
        if permit.scope_id != self.scope_id or permit.owner_token != self.token:
            raise DeploymentOwnershipDefect(
                "owner permit is stale or outside this deployment"
            )

    async def require_current(self, permit: OwnerPermit) -> None:
        self.require_issuer(permit)
        async with self.database.connect() as connection:
            await connection.execute(text("SELECT 1"))
            if permit.parent_invocation_id is not None:
                current = await connection.scalar(
                    select(native_invocation.c.id)
                    .join(
                        native_attempt,
                        native_attempt.c.id == native_invocation.c.attempt_id,
                    )
                    .where(
                        native_invocation.c.id == UUID(permit.parent_invocation_id),
                        native_attempt.c.owner_epoch == str(self.token),
                        native_tool_admission_open,
                    )
                )
                if current is None:
                    raise NativeDefect("parent native invocation is no longer current")
            elif permit.operation_id.startswith("jarvis-native:"):
                attempt = (
                    (
                        await connection.execute(
                            select(
                                native_attempt.c.owner_epoch,
                                native_tool_admission_open.label("open"),
                            ).where(
                                native_attempt.c.id
                                == UUID(
                                    permit.operation_id.removeprefix("jarvis-native:")
                                )
                            )
                        )
                    )
                    .mappings()
                    .one_or_none()
                )
                if attempt is not None and attempt["owner_epoch"] != str(self.token):
                    raise NativeDefect("native attempt authority is no longer current")
                if attempt is not None and not attempt["open"]:
                    raise AdmissionClosed(
                        "native attempt authority is no longer current"
                    )


class ExactToolBudgetFactory:
    def create(self, plan: FrozenToolPlan) -> BudgetState:
        return RunBudgetState(plan.profile.run_limits)
