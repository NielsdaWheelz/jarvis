"""One owner-authored Jarvis turn carried by the contained Antigravity CLI."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID, uuid4

from fastapi.encoders import jsonable_encoder
from llm_agent_kernel import (
    CancellationToken,
    Checkpoint,
    InputId,
    NativeDefect,
    NativeDispatchLineage,
)
from llm_agent_kernel.interactive import (
    InteractiveAppError,
    InteractivePermission,
    InteractiveRequest,
    InteractiveResult,
    InteractiveToolCall,
    run_interactive,
)
from llm_agent_kernel.native_contract import NativeInvocationProposal, NativeRejected
from llm_tools import (
    ToolId,
    canonical_json_bytes,
    render_prompt,
    validate_tool_input,
)
from provider_runtime.agent_runtime import freeze_json_value
from provider_runtime.agent_runtime.antigravity_acp import AcpLaunch, AcpSelection
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, func, insert, select, update
from sqlalchemy.engine import RowMapping

from jarvis.admission import ExactToolBudgetFactory, JarvisOwner
from jarvis.citation_sources import bind_sources
from jarvis.db import (
    action,
    active_native_attempt,
    agy_chat_turn,
    agy_permission_receipt,
    agy_session_binding,
    message,
    native_attempt,
    native_input_delivery,
    native_invocation,
)
from jarvis.home_reads import conversation_page
from jarvis.messages import StoredMessage, cancel_unentered_actions, latest_control
from jarvis.native_journal import PostgresNativeJournal, dispatch_reply
from jarvis.native_protocol import (
    NATIVE_OUTPUT_NAME,
    Answered,
    ExternalReconciliationWait,
    JarvisTerminal,
    Partial,
    render_terminal,
)
from jarvis.native_publication import NativeContentDefect, publish_product
from jarvis.ownership import Database, lock_conversation

if TYPE_CHECKING:
    from jarvis.native_runtime import NativeInputs, NativeRunner

LOGGER = logging.getLogger(__name__)
_PERMISSION_SECONDS = 120
ACP_REQUEST_SCHEMA = "jarvis-interactive-request.v1"
HOST_CONFIG = Path("/etc/jarvis/antigravity-personal.json")
_HISTORY = "jarvis_history"
_HISTORY_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}


class HostConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    binary: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    settings: str
    profile: str
    workspace: str
    bridge_directory: str
    bridge_gid: int = Field(ge=0)
    launcher: list[str] = Field(min_length=1)
    enrollment: str = Field(min_length=1, max_length=128)
    tier: str = Field(min_length=1)
    qualified: list[tuple[str, str]]

    @classmethod
    def load(cls, path: Path = HOST_CONFIG) -> HostConfig:
        config = cls.model_validate_json(path.read_bytes())
        for value in (
            config.binary,
            config.profile,
            config.settings,
            config.workspace,
            config.bridge_directory,
            config.launcher[0],
        ):
            if not Path(value).is_absolute():
                raise ValueError("subscriber host paths must be absolute")
        return config


class PermissionChoiceConflict(ValueError):
    """The selected option is stale, forged or contrary to an accepted choice."""


@dataclass(slots=True)
class PendingPermission:
    submission_id: str
    turn_id: UUID
    value: InteractivePermission
    choice: asyncio.Future[str]


class Permissions:
    def __init__(self, owner: JarvisOwner) -> None:
        self.owner = owner
        self.active: PendingPermission | None = None
        self._deciding = asyncio.Lock()

    def view(self, submission_id: str | None = None) -> dict[str, object] | None:
        active = self.active
        if active is None or active.choice.done():
            return None
        if submission_id is not None and submission_id != active.submission_id:
            return None
        return {
            "id": active.value.id,
            "submission_id": active.submission_id,
            "action": active.value.action,
            "target": active.value.target,
            "options": [
                {"id": identifier, "label": label}
                for identifier, label in active.value.options
            ],
        }

    async def answer(
        self, submission_id: str, permission_id: str, option_id: str
    ) -> None:
        async with self._deciding, self.owner.database.begin() as connection:
            previous = await connection.scalar(
                select(agy_permission_receipt.c.option_id)
                .join(message, message.c.id == agy_permission_receipt.c.app_turn_id)
                .where(
                    message.c.source_conversation_id == self.owner.scope_id,
                    message.c.source == "web",
                    message.c.source_message_id == submission_id,
                    agy_permission_receipt.c.permission_id == permission_id,
                )
            )
            if previous == option_id:
                return
            active = self.active
            if (
                previous is not None
                or active is None
                or active.submission_id != submission_id
                or active.value.id != permission_id
                or active.choice.done()
                or option_id
                not in {identifier for identifier, _ in active.value.options}
            ):
                raise PermissionChoiceConflict("permission is no longer available")
            await connection.execute(
                insert(agy_permission_receipt).values(
                    app_turn_id=active.turn_id,
                    permission_id=permission_id,
                    option_id=option_id,
                )
            )
        if not active.choice.done():
            active.choice.set_result(option_id)


async def retire_binding(database: Database, scope: str) -> None:
    async with database.begin() as connection:
        await lock_conversation(connection, scope)
        if (
            await connection.scalar(
                select(agy_chat_turn.c.app_turn_id)
                .where(
                    agy_chat_turn.c.conversation_id == scope,
                    agy_chat_turn.c.state.in_(("prepared", "possibly_sent")),
                )
                .limit(1)
            )
            is not None
        ):
            raise ValueError(
                "stop the active subscriber turn before retiring its session"
            )
        await connection.execute(
            update(agy_session_binding)
            .where(
                agy_session_binding.c.conversation_id == scope,
                agy_session_binding.c.retired_at.is_(None),
            )
            .values(retired_at=func.now())
        )


async def resolve_unknown(
    database: Database,
    scope: str,
    turn_id: UUID,
    *,
    discard_queued: bool,
) -> None:
    async with database.begin() as connection:
        await lock_conversation(connection, scope)
        if (
            await connection.scalar(
                select(agy_chat_turn.c.app_turn_id).where(
                    agy_chat_turn.c.app_turn_id == turn_id,
                    agy_chat_turn.c.conversation_id == scope,
                    agy_chat_turn.c.state == "unknown",
                )
            )
            is None
        ):
            raise ValueError("unknown subscriber turn was not found")
        if (
            not discard_queued
            and await connection.scalar(
                select(action.c.id)
                .where(
                    action.c.origin_message_id == turn_id,
                    action.c.status.in_(("queued", "executing", "uncertain")),
                )
                .limit(1)
            )
            is not None
        ):
            raise ValueError("reconcile effects on the original turn first")
        if discard_queued:
            queued = (
                (
                    await connection.execute(
                        update(agy_chat_turn)
                        .where(
                            agy_chat_turn.c.conversation_id == scope,
                            agy_chat_turn.c.state == "queued",
                        )
                        .values(
                            state="settled",
                            result={
                                "status": "cancelled",
                                "response_id": None,
                                "input_outcomes": [],
                            },
                        )
                        .returning(agy_chat_turn.c.app_turn_id)
                    )
                )
                .scalars()
                .all()
            )
            await connection.execute(
                update(message)
                .where(message.c.id.in_(queued))
                .values(request_state="stopped", processed_at=func.now())
            )
        await connection.execute(
            update(message)
            .where(
                message.c.id == turn_id,
                message.c.source_conversation_id == scope,
                message.c.role == "owner",
                message.c.route_owner == "antigravity_personal",
                message.c.request_state == "waiting",
                message.c.wait_reason == "configuration",
                message.c.processing_parked_at.is_(None),
            )
            .values(request_state="stopped", wait_reason=None, processed_at=func.now())
        )
        await connection.execute(
            update(agy_chat_turn)
            .where(agy_chat_turn.c.app_turn_id == turn_id)
            .values(
                state="settled",
                result=agy_chat_turn.c.result.op("||")(
                    {"owner_reconciled": True, "discarded_queued": discard_queued}
                ),
            )
        )


def turn_owns_attempt() -> ColumnElement[bool]:
    """Recognize the armed turn and delivery that this subscriber can settle."""
    turn = agy_chat_turn.c
    binding = agy_session_binding.c
    delivery = native_input_delivery.c
    attempt = native_attempt.c
    return (
        select(attempt.id)
        .join(native_input_delivery, delivery.attempt_id == attempt.id)
        .join(message, message.c.id == delivery.message_id)
        .join(agy_session_binding, binding.conversation_id == attempt.conversation_id)
        .where(
            turn.state == "possibly_sent",
            turn.attempt_id == attempt.id,
            binding.id == turn.binding_id,
            message.c.id == turn.app_turn_id,
            turn.conversation_id == attempt.conversation_id,
            message.c.source_conversation_id == turn.conversation_id,
            message.c.route_owner == "antigravity_personal",
            message.c.role == "owner",
            delivery.mode == "interactive",
            attempt.request_fingerprint == turn.request_digest,
            attempt.request
            == func.jsonb_build_object(
                "schema_version",
                ACP_REQUEST_SCHEMA,
                "input_id",
                turn.app_turn_id,
                "session_id",
                binding.native_session_id,
            ),
            attempt.product_outcome.is_(None),
            attempt.terminal_at.is_(None),
            ~attempt.recovery_pending,
        )
        .correlate(agy_chat_turn)
        .exists()
    )


async def recover_interactive(runner: NativeRunner) -> None:
    owner = runner.owner
    async with owner.database.begin() as connection:
        await lock_conversation(connection, owner.scope_id)
        await connection.execute(
            update(agy_chat_turn)
            .where(
                agy_chat_turn.c.conversation_id == owner.scope_id,
                agy_chat_turn.c.state == "prepared",
            )
            .values(state="queued")
        )
        stale = (
            (
                await connection.execute(
                    select(agy_chat_turn).where(
                        agy_chat_turn.c.conversation_id == owner.scope_id,
                        agy_chat_turn.c.state == "possibly_sent",
                    )
                )
            )
            .mappings()
            .all()
        )
    for turn in stale:
        await settle(
            runner,
            turn["app_turn_id"],
            InteractiveResult("unknown", failure="host_restart"),
        )


async def run_owner_chat(runner: NativeRunner, cancellation: CancellationToken) -> bool:
    owner = runner.owner
    async with owner.database.begin() as connection:
        await lock_conversation(connection, owner.scope_id)
        if (
            cancellation.cancelled
            or await connection.scalar(latest_control(owner.scope_id)) == "pause"
        ):
            return False
        if (
            await connection.scalar(
                select(agy_chat_turn.c.app_turn_id)
                .where(
                    agy_chat_turn.c.conversation_id == owner.scope_id,
                    agy_chat_turn.c.state.in_(("prepared", "possibly_sent", "unknown")),
                )
                .limit(1)
            )
            is not None
        ):
            return False
        if (
            await connection.scalar(
                select(native_attempt.c.id)
                .where(
                    native_attempt.c.conversation_id == owner.scope_id,
                    active_native_attempt,
                )
                .limit(1)
            )
            is not None
        ):
            return False
        head = (
            (
                await connection.execute(
                    select(agy_chat_turn)
                    .join(message, message.c.id == agy_chat_turn.c.app_turn_id)
                    .where(
                        agy_chat_turn.c.conversation_id == owner.scope_id,
                        agy_chat_turn.c.state == "queued",
                        message.c.route_owner == "antigravity_personal",
                        message.c.request_state == "pending",
                    )
                    .order_by(message.c.created_at, message.c.id)
                    .limit(1)
                )
            )
            .mappings()
            .one_or_none()
        )
        if head is None:
            return False
        await connection.execute(
            update(agy_chat_turn)
            .where(agy_chat_turn.c.app_turn_id == head["app_turn_id"])
            .values(state="prepared")
        )
    item = await runner.store.message_by_id(head["app_turn_id"])
    if item is None or item.source_message_id is None:
        raise NativeDefect("registered subscriber input is missing")
    try:
        host = HostConfig.load()
    except (OSError, ValueError):
        await settle(
            runner, item.id, InteractiveResult("failed", failure="unqualified_host")
        )
        return True
    selection = (head["model"], head["effort"])
    if selection not in host.qualified:
        await settle(
            runner, item.id, InteractiveResult("failed", failure="unqualified_model")
        )
        return True

    from jarvis.native_runtime import NativeInputs

    plan = runner.definitions.plans["main"]
    cutoff = (await runner.memory.library.ready_view()).admitted_through
    checkpoint = NativeInputs(
        owner=owner,
        store=runner.store,
        memory_cutoff=cutoff,
        cancellation=cancellation,
    )
    journal = PostgresNativeJournal(
        owner.database,
        definition=runner.definitions.main,
        plan=plan,
        owner=owner,
        memory=runner.memory,
    )
    adapter = ChatTurn(runner, item, head["request_digest"], host, journal, checkpoint)
    session_id = await adapter.existing_session()
    content = adapter.content()
    request = InteractiveRequest(
        turn_id=str(item.id),
        session_id=session_id,
        cwd=Path(host.workspace),
        selection=AcpSelection(*selection),
        content=content,
        instructions=(
            render_prompt(runner.definitions.main.role.instructions)
            + f"\nThe current Jarvis request ID is {item.id}. "
            "Use jarvis_history when earlier conversation is relevant. "
            "Use the finish tool to submit the final Jarvis response and then "
            "return exactly the receipt that finish gives you as your last message."
        ),
        client_name="jarvis",
        client_version=version("jarvis"),
        bridge_directory=Path(host.bridge_directory),
        relay_command=(sys.executable, "-m", "llm_agent_kernel.mcp_stdio"),
        tools=adapter.tools,
        finish_schema=JarvisTerminal.model_json_schema(),
        permission_seconds=_PERMISSION_SECONDS,
        bridge_gid=host.bridge_gid or None,
    )
    stop = adapter.stop

    async def reflect_cancel() -> None:
        while not cancellation.cancelled:
            async with owner.database.connect() as connection:
                allowed = await connection.scalar(
                    select(agy_chat_turn.c.state)
                    .where(agy_chat_turn.c.app_turn_id == item.id)
                    .outerjoin(
                        native_attempt,
                        native_attempt.c.id == agy_chat_turn.c.attempt_id,
                    )
                    .where(native_attempt.c.fenced_at.is_(None))
                )
            if allowed not in ("prepared", "possibly_sent"):
                break
            try:
                async with asyncio.timeout(1):
                    await cancellation.wait()
            except TimeoutError:
                continue
        stop.set()

    cancelled = asyncio.create_task(reflect_cancel())
    try:
        result = await run_interactive(
            AcpLaunch(
                Path(host.binary),
                host.sha256,
                Path(host.profile),
                tuple(host.launcher),
                expected_tier=host.tier,
                settings=Path(host.settings),
            ),
            request,
            adapter,
            stop,
        )
    except InteractiveAppError:
        async with owner.database.connect() as connection:
            state = await connection.scalar(
                select(agy_chat_turn.c.state).where(
                    agy_chat_turn.c.app_turn_id == item.id
                )
            )
        result = InteractiveResult(
            "unknown" if state == "possibly_sent" else "failed",
            failure="app_authority",
        )
    finally:
        cancelled.cancel()
        await asyncio.gather(cancelled, return_exceptions=True)
    if adapter.deferred_before_arm or (
        result.status == "cancelled" and cancellation.cancelled
    ):
        async with owner.database.begin() as connection:
            await lock_conversation(connection, owner.scope_id)
            deferred = await connection.scalar(
                update(agy_chat_turn)
                .where(
                    agy_chat_turn.c.app_turn_id == item.id,
                    agy_chat_turn.c.state == "prepared",
                )
                .values(state="queued")
                .returning(agy_chat_turn.c.app_turn_id)
            )
        if deferred is not None:
            return False
    await settle(runner, item.id, result)
    await runner.memory.publish()
    return True


async def settle(
    runner: NativeRunner, turn_id: UUID, result: InteractiveResult
) -> None:
    owner = runner.owner
    async with owner.database.begin() as connection:
        await lock_conversation(connection, owner.scope_id)
        turn = (
            (
                await connection.execute(
                    select(agy_chat_turn, turn_owns_attempt().label("owns_attempt"))
                    .where(
                        agy_chat_turn.c.app_turn_id == turn_id,
                        agy_chat_turn.c.conversation_id == owner.scope_id,
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .one()
        )
        if turn["state"] not in ("prepared", "possibly_sent"):
            return
        claim = turn["attempt_id"]
        if claim is not None and not turn["owns_attempt"]:
            raise NativeDefect("subscriber turn does not own its native attempt")
        status, failure = result.status, result.failure
        outcomes: list[dict[str, object]] = []
        response_id = None
        if status == "completed":
            final = result.value
            if claim is None or not isinstance(final, JarvisTerminal):
                raise NativeDefect("completed subscriber turn lacks its armed finish")
            row = (
                (
                    await connection.execute(
                        select(message).where(message.c.id == turn_id)
                    )
                )
                .mappings()
                .one()
            )
            try:
                async with connection.begin_nested():
                    outcomes, response_id = await publish_product(
                        connection,
                        owner,
                        str(claim),
                        {turn_id: row},
                        final,
                        render_terminal(final),
                        workspace=runner.workspace,
                        interactive=True,
                    )
            except NativeContentDefect:
                status, failure = "failed", "product_content_rejected"
                LOGGER.warning(
                    "subscriber publication failed: attempt=%s reason=%s",
                    claim,
                    failure,
                )
        if status != "completed":
            now = datetime.now(UTC)
            await cancel_unentered_actions(connection, (turn_id,), now)
            unknown = status == "unknown"
            await connection.execute(
                update(message)
                .where(
                    message.c.id == turn_id,
                    message.c.source_conversation_id == owner.scope_id,
                    message.c.role == "owner",
                    message.c.route_owner == "antigravity_personal",
                )
                .values(
                    request_state="waiting" if unknown else "stopped",
                    wait_reason="configuration" if unknown else None,
                    processed_at=None if unknown else now,
                )
            )
        result_record = {
            "status": status,
            "response_id": response_id,
            "failure": failure,
            "input_outcomes": outcomes,
        }
        if claim is not None:
            await connection.execute(
                update(native_attempt)
                .where(native_attempt.c.id == claim)
                .values(
                    fenced_at=func.now(),
                    terminal_at=func.now(),
                    terminal={
                        "schema": ACP_REQUEST_SCHEMA,
                        "status": result.status,
                        "stop_reason": result.stop_reason,
                    },
                    recovery_pending=False,
                    product_outcome=result_record,
                )
            )
        await connection.execute(
            update(agy_chat_turn)
            .where(agy_chat_turn.c.app_turn_id == turn_id)
            .values(
                state="unknown" if status == "unknown" else "settled",
                stop_reason=result.stop_reason,
                result=result_record,
            )
        )


class ChatTurn:
    def __init__(
        self,
        runner: NativeRunner,
        item: StoredMessage,
        digest: str,
        host: HostConfig,
        journal: PostgresNativeJournal,
        checkpoint: NativeInputs,
    ) -> None:
        self.runner = runner
        self.stop = asyncio.Event()
        self.deferred_before_arm = False
        self.owner = runner.owner
        self.item = item
        self.submission_id = cast(str, item.source_message_id)
        self.digest = digest
        self.host = host
        self.journal = journal
        self.checkpoint = checkpoint
        self.plan = journal.plan
        self.budget = ExactToolBudgetFactory().create(self.plan)
        self.attempt_id = uuid4()
        self.permit = self.owner.permit("jarvis-native:" + str(self.attempt_id))
        self.dispatcher = runner.dispatcher_factory(checkpoint, journal)
        self.dispatcher.on_effect_settled = runner.notify_work
        runner.track_dispatcher(self.dispatcher)
        self.bindings = {
            str(grant.id).replace(".", "__"): self.plan.catalog_view.binding(grant.id)
            for grant in self.plan.profile.ordered_grants
            if not str(grant.id).startswith("agent.")
        }
        self.tools: tuple[dict[str, object], ...] = (
            {
                "name": _HISTORY,
                "description": "Read the latest canonical Jarvis conversation.",
                "inputSchema": _HISTORY_SCHEMA,
            },
            *(
                {
                    "name": name,
                    "description": binding.spec.summary,
                    "inputSchema": binding.spec.input_schema.presentation,
                }
                for name, binding in self.bindings.items()
            ),
        )
        self.binding: RowMapping | None = None

    async def existing_session(self) -> str | None:
        async with self.owner.database.begin() as connection:
            await lock_conversation(connection, self.owner.scope_id)
            self.binding = (
                (
                    await connection.execute(
                        select(agy_session_binding).where(
                            agy_session_binding.c.conversation_id
                            == self.owner.scope_id,
                            agy_session_binding.c.retired_at.is_(None),
                        )
                    )
                )
                .mappings()
                .one_or_none()
            )
            if self.binding is None:
                return None
            if (
                self.binding["host_profile"] != self.host.enrollment
                or self.binding["cwd"] != self.host.workspace
            ):
                await connection.execute(
                    update(agy_session_binding)
                    .where(agy_session_binding.c.id == self.binding["id"])
                    .values(retired_at=func.now())
                )
                self.binding = None
                return None
        return self.binding["native_session_id"]

    def content(self) -> tuple[dict[str, object], ...]:
        # Original file bytes stay behind Jarvis attachment authorization. The
        # item names precisely which records the owner explicitly attached.
        contents: list[dict[str, object]] = [{"type": "text", "text": self.item.text}]
        manifest = self.item.trace.get("attachment_manifest")
        ref = (self.item.home or {}).get("ref")
        if manifest or ref is not None:
            contents.append(
                {
                    "type": "resource",
                    "resource": {
                        "uri": f"jarvis://submissions/{self.item.id}",
                        "mimeType": "application/json",
                        "text": json.dumps({"attachments": manifest, "reference": ref}),
                    },
                }
            )
        return tuple(contents)

    async def arm(self, session_id: str) -> None:
        scope = self.owner.scope_id
        async with self.owner.database.begin() as connection:
            await lock_conversation(connection, scope)
            state = await connection.scalar(
                select(agy_chat_turn.c.state).where(
                    agy_chat_turn.c.app_turn_id == self.item.id
                )
            )
            if state != "prepared":
                raise NativeDefect("subscriber turn no longer has dispatch authority")
            if (
                self.checkpoint.cancellation.cancelled
                or not self.runner.owner_attached()
                or await connection.scalar(latest_control(scope)) == "pause"
            ):
                self.deferred_before_arm = True
                raise NativeDefect("subscriber prompt deferred before submission")
            if self.binding is None:
                binding_id = uuid4()
                await connection.execute(
                    insert(agy_session_binding).values(
                        id=binding_id,
                        conversation_id=scope,
                        host_profile=self.host.enrollment,
                        cwd=self.host.workspace,
                        native_session_id=session_id,
                    )
                )
            else:
                binding_id = self.binding["id"]
                if self.binding["native_session_id"] != session_id:
                    raise NativeDefect(
                        "subscriber resume changed the bound native session"
                    )
            sequence = (
                await connection.scalar(
                    select(func.max(native_attempt.c.attempt_seq)).where(
                        native_attempt.c.conversation_id == scope
                    )
                )
                or 0
            ) + 1
            await connection.execute(
                insert(native_attempt).values(
                    id=self.attempt_id,
                    conversation_id=scope,
                    attempt_seq=sequence,
                    owner_epoch=str(self.owner.token),
                    request_fingerprint=self.digest,
                    request={
                        "schema_version": ACP_REQUEST_SCHEMA,
                        "input_id": str(self.item.id),
                        "session_id": session_id,
                    },
                    armed_at=datetime.now(UTC),
                )
            )
            await connection.execute(
                insert(native_input_delivery).values(
                    attempt_id=self.attempt_id,
                    message_id=self.item.id,
                    ordinal=1,
                    mode="interactive",
                    state="recorded",
                    was_waking=True,
                    delivery_id=str(self.item.id),
                )
            )
            await connection.execute(
                update(agy_chat_turn)
                .where(agy_chat_turn.c.app_turn_id == self.item.id)
                .values(
                    state="possibly_sent",
                    binding_id=binding_id,
                    attempt_id=self.attempt_id,
                )
            )
        self.runner.presence.arm(self.attempt_id)

    async def require_current(self) -> None:
        await self.owner.require_current(self.permit)
        if self.stop.is_set() or await self.runner.store.paused(self.owner.scope_id):
            raise NativeDefect("subscriber turn no longer has action authority")

    async def observe(self, session_id: str, update: dict[str, object]) -> None:
        self.runner.presence.interactive(session_id, update)

    async def choose_permission(self, permission: InteractivePermission) -> str | None:
        if self.runner.permissions.active is not None:
            return None
        active = PendingPermission(
            self.submission_id,
            self.item.id,
            permission,
            asyncio.get_running_loop().create_future(),
        )
        self.runner.permissions.active = active
        try:
            return await active.choice
        finally:
            self.runner.permissions.active = None

    async def call_tool(self, call: InteractiveToolCall) -> dict[str, object]:
        await self.require_current()
        if call.turn_id != str(self.item.id):
            raise NativeDefect("tool is outside its subscriber turn")
        if call.name == _HISTORY:
            if call.arguments:
                raise ValueError("jarvis_history takes no arguments")
            async with self.owner.database.connect() as connection:
                items, _ = await conversation_page(connection, self.owner.scope_id)
            records = jsonable_encoder(items[-12:])
            return {
                "content": [
                    {"type": "text", "text": canonical_json_bytes(records).decode()}
                ]
            }
        binding = self.bindings.get(call.name)
        if binding is None:
            raise ValueError("unknown app tool")
        arguments = call.arguments
        rejection = None
        try:
            validated = validate_tool_input(binding, arguments)
        except (TypeError, ValueError):
            validated = None
            rejection = NativeRejected(
                "invalid_arguments", "arguments do not match the app tool"
            )
        if "request_ref" in arguments and arguments["request_ref"] != str(self.item.id):
            validated = None
            rejection = NativeRejected(
                "invalid_arguments", "request_ref is outside this turn"
            )
        proposal = NativeInvocationProposal(
            str(self.attempt_id),
            canonical_json_bytes([call.bridge_id, call.request_id]).decode(),
            ToolId(str(binding.spec.id)),
            freeze_json_value(cast(Any, arguments)),
            call.argument_digest,
            self.plan.plan_revision,
            binding.spec.tool_contract_revision,
            binding.implementation_revision,
            binding.policy_revision,
            (InputId(str(self.item.id)),),
            Checkpoint(str(self.item.id)),
            rejection,
        )
        invocation = await self.journal.record_invocation(
            proposal, reject_unanswered_replay=True
        )
        reply = invocation.reply
        if reply is None:
            result: Any = rejection
            if result is None:
                result = await self.dispatcher.dispatch(
                    binding=binding,
                    validated_input=validated,
                    plan=self.plan,
                    budgets=self.budget,
                    cancellation=self.checkpoint.cancellation,
                    lineage=NativeDispatchLineage(
                        proposal.attempt_id,
                        invocation.invocation_id,
                        invocation.ordinal,
                        self.permit,
                        proposal.input_ids,
                        proposal.through_checkpoint,
                        self.journal.definition.fingerprint,
                    ),
                )
            reply = dispatch_reply(result)
            await self.journal.record_reply(invocation.invocation_id, reply)
        return {
            "content": [{"type": "text", "text": reply.text}],
            "isError": not reply.success,
        }

    async def validate_finish(self, arguments: dict[str, object]) -> JarvisTerminal:
        final = JarvisTerminal.from_seal(NATIVE_OUTPUT_NAME, arguments)
        references = {item.input_id for item in final.input_outcomes}
        references.update(item.request_id for item in final.sources)
        if (present := getattr(final.response, "present", None)) is not None:
            references.add(present.request_id)
        response = final.response
        if (
            isinstance(response, Answered | Partial)
            and response.todo_result is not None
        ):
            references.add(response.todo_result.request_id)
        if references - {str(self.item.id)}:
            raise ValueError("finish references a different request")
        async with self.owner.database.connect() as connection:
            delivered = await connection.scalar(
                select(agy_chat_turn.c.app_turn_id).where(
                    agy_chat_turn.c.app_turn_id == self.item.id,
                    agy_chat_turn.c.conversation_id == self.owner.scope_id,
                    agy_chat_turn.c.attempt_id == self.attempt_id,
                    turn_owns_attempt(),
                )
            )
        if delivered is None:
            raise ValueError("finish requires the delivered owner input")
        actions = {
            UUID(ref)
            for item in final.input_outcomes
            if isinstance(item, ExternalReconciliationWait)
            for ref in item.action_refs
        }
        if (
            isinstance(response, Answered | Partial)
            and response.send_request is not None
        ):
            actions.add(UUID(response.send_request))
        if final.sources:
            grant = (
                None
                if self.runner.workspace is None
                else self.runner.workspace.enrollment()
            )
            async with self.owner.database.connect() as connection:
                grounded = await bind_sources(
                    connection,
                    self.owner.scope_id,
                    self.attempt_id,
                    {self.item.id},
                    set(),
                    final.sources,
                    grant,
                )
            if len(grounded) != len(final.sources) or any(
                item["state"] != "available" for item in grounded
            ):
                raise ValueError("finish refers to an unverified source")
        if actions:
            async with self.owner.database.connect() as connection:
                recorded = set(
                    (
                        await connection.execute(
                            select(action.c.id)
                            .join(
                                native_invocation,
                                native_invocation.c.action_id == action.c.id,
                            )
                            .where(
                                native_invocation.c.attempt_id == self.attempt_id,
                                action.c.origin_message_id == self.item.id,
                                action.c.id.in_(actions),
                            )
                        )
                    ).scalars()
                )
            if actions != recorded:
                raise ValueError("finish refers to an unrecorded action")
        return final
