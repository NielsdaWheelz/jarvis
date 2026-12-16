"""PostgreSQL journal for kernel requests, provider evidence and sealed replies."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields, is_dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import TYPE_CHECKING, Any, Literal, cast
from uuid import UUID, uuid4

from llm_agent_kernel import (
    Checkpoint,
    DispatchCompleted,
    DispatchSuspended,
    HostRef,
    InputId,
    InvocationRecord,
    NativeDefect,
    NativeDefinition,
    NativeDelivery,
    NativeInvocationProposal,
    NativeRecovery,
    NativeRejected,
    NativeReply,
    NativeRequest,
    WaitingFor,
)
from llm_tools import (
    FrozenToolPlan,
    PromptAttribute,
    PromptAttributeName,
    PromptJson,
    PromptSection,
    PromptSectionKind,
    PromptSections,
    PromptText,
    ToolEffect,
    ToolResult,
    canonical_json_bytes,
)
from provider_runtime.agent_runtime import (
    AgentAccepted,
    AgentAttempt,
    AgentControlReceipt,
    AgentNotSubmitted,
    AgentSubmission,
    AgentSubmissionRejected,
    AgentTerminal,
    AgentTurnRef,
    FrozenJsonDict,
    JsonObject,
    JsonSchemaAgentOutput,
    NativeTerminalEvidence,
    decode_agent_output,
    ref_to_json,
    terminal_from_json,
    terminal_to_json,
    thaw_json_value,
)
from provider_runtime.agent_runtime.neon_control import NeonControlError
from sqlalchemy import ColumnElement, RowMapping, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.actions import published_workspace_uncertainty, recorded_action_result
from jarvis.agent_tools import (
    AGENT_WRITE_IDS,
    MCP_CALLBACK_OPERATIONS,
    AgentActionInput,
)
from jarvis.codex_config import NATIVE_ROUTES
from jarvis.db import (
    active_native_attempt,
    message,
    native_attempt,
    native_input_delivery,
    native_invocation,
    proven_native_delivery,
    read_position,
)
from jarvis.messages import (
    current_native_retry,
    latest_control,
    live_waking_input,
    native_retry_pin,
)
from jarvis.native_protocol import (
    NATIVE_OUTPUT_NAME,
    NATIVE_REQUEST_SCHEMA,
    JarvisNativeMessage,
    JarvisTerminal,
)
from jarvis.ownership import (
    Database,
    DeploymentOwnershipDefect,
    lock_conversation,
    memory_is_admitted,
)
from jarvis.write_tools import WRITE_TOOL_IDS

if TYPE_CHECKING:
    from provider_runtime.agent_runtime.neon_control import (
        NeonChildFacts,
        NeonControl,
        NeonFirstSampleRefusal,
        NeonLease,
    )

    from jarvis.admission import JarvisOwner
    from jarvis.memory_service import MemoryService


LOGGER = logging.getLogger(__name__)
NEON_REFILL_INTERVAL = timedelta(seconds=60)


def neon_capacity_evidence(
    status: str, retry_after: float | None, now: datetime
) -> dict[str, object]:
    return {
        "status": status,
        "requires_billing_probe": status == "prepaid_depleted",
        "check_after": (
            now + max(NEON_REFILL_INTERVAL, timedelta(seconds=retry_after or 0))
        ).isoformat(),
    }


def _contains_nul(value: object) -> bool:
    pending = [value]
    while pending:
        current = pending.pop()
        if isinstance(current, str) and "\x00" in current:
            return True
        if isinstance(current, dict):
            for key, item in cast(dict[str, object], current).items():
                pending.extend((key, item))
        elif isinstance(current, list):
            pending.extend(cast(list[object], current))
    return False


def _sections_json(sections: PromptSections) -> list[dict[str, object]]:
    values: list[dict[str, object]] = []
    for section in sections.sections:
        body = section.body
        values.append(
            {
                "kind": str(section.kind),
                "attributes": [
                    {"name": str(item.name), "value": item.value}
                    for item in section.attributes
                ],
                "body": None
                if body is None
                else {"text": body.text}
                if isinstance(body, PromptText)
                else {"json": body.value}
                if isinstance(body, PromptJson)
                else {"sections": _sections_json(body)},
            }
        )
    return values


def _sections(value: Any) -> PromptSections:
    return PromptSections(
        PromptSection(
            PromptSectionKind(item["kind"]),
            tuple(
                PromptAttribute(
                    PromptAttributeName(attribute["name"]), attribute["value"]
                )
                for attribute in item["attributes"]
            ),
            None
            if item["body"] is None
            else PromptText(item["body"]["text"])
            if "text" in item["body"]
            else PromptJson(item["body"]["json"])
            if "json" in item["body"]
            else _sections(item["body"]["sections"]),
        )
        for item in value
    )


@dataclass(frozen=True, slots=True)
class SealedNativeTurn:
    attempt_id: str
    output: JsonSchemaAgentOutput
    terminal: AgentTerminal

    def decode_final(self) -> JarvisTerminal:
        value = decode_agent_output(self.output, self.terminal)
        return JarvisTerminal.from_seal(self.output.name, thaw_json_value(value))


class NeonOpeningUnavailable(NativeDefect):
    """The host could not arm the tree before preparing a stock request."""


async def recover_sealed_turn(
    connection: AsyncConnection, scope: str, attempt_id: str
) -> SealedNativeTurn | None:
    """Reopen inference facts without current provider or execution authority."""
    row = (
        (
            await connection.execute(
                select(
                    native_attempt.c.conversation_id,
                    native_attempt.c.terminal,
                    native_attempt.c.request["provider_attempt"].label(
                        "provider_attempt"
                    ),
                    native_attempt.c.request["output"].label("output"),
                    native_attempt.c.request["input_ids"].label("input_ids"),
                    native_attempt.c.request["route"].as_string().label("route"),
                    native_attempt.c.request["schema_version"]
                    .as_string()
                    .label("request_schema"),
                    native_attempt.c.native_binding,
                ).where(native_attempt.c.id == UUID(attempt_id))
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None or row["terminal"] is None:
        return None
    if row["conversation_id"] != scope:
        raise NativeDefect("sealed inference is outside this conversation")
    output: dict[str, Any] = row["output"]
    if row["request_schema"] != NATIVE_REQUEST_SCHEMA or output != {
        "name": NATIVE_OUTPUT_NAME,
        "schema": JarvisNativeMessage.model_json_schema(),
    }:
        raise NativeDefect(
            "retired native contract requires original-release settlement"
        )
    terminal = terminal_from_json(row["terminal"])
    prepared = AgentAttempt(**row["provider_attempt"])
    if (
        not isinstance(terminal.evidence, NativeTerminalEvidence)
        or terminal.evidence.attempt != prepared
        or prepared.attempt_id != attempt_id
    ):
        raise NativeDefect("product recovery requires original sealed native evidence")
    binding = row["native_binding"]
    ref = terminal.evidence.native_ref
    route = row["route"]
    if (
        route not in NATIVE_ROUTES
        or not isinstance(ref, AgentTurnRef)
        or ref.session_ref.profile_key != route
        or binding != _turn_binding(ref)
    ):
        raise NativeDefect("native terminal changed the prepared account or binding")
    # Retain the opening evidence check. Delivered rows authorize settlement.
    for input_id in row["input_ids"]:
        InputId(input_id)
    return SealedNativeTurn(
        attempt_id,
        JsonSchemaAgentOutput(output["name"], output["schema"]),
        terminal,
    )


def _turn_binding(turn: AgentTurnRef) -> dict[str, object]:
    return {
        "session_ref": thaw_json_value(ref_to_json(turn.session_ref)),
        "native_turn_id": turn.native_turn_id,
    }


def _provider_binding(definition: NativeDefinition) -> dict[str, str]:
    provider = definition.provider
    return {
        "backend": provider.backend,
        "transport": provider.transport,
        "model": provider.model_key,
        "effort": provider.reasoning,
    }


def _route_request_fingerprint(
    request: NativeRequest, document: dict[str, object]
) -> str:
    return sha256(
        canonical_json_bytes(
            {
                "request": request.fingerprint,
                "route": document["route"],
                "provider": document["provider"],
                "definition_fingerprint": document["definition_fingerprint"],
                "provider_attempt": document["provider_attempt"],
            }
        )
    ).hexdigest()


class PostgresNativeJournal:
    def __init__(
        self,
        database: Database,
        *,
        definition: NativeDefinition,
        plan: FrozenToolPlan,
        owner: JarvisOwner,
        memory: MemoryService,
        neon_control: NeonControl | None = None,
        on_armed: Callable[[UUID], None] | None = None,
    ) -> None:
        self.database = database
        self.definition = definition
        self.plan = plan
        self.owner = owner
        self.memory = memory
        self.neon_control = neon_control
        self.on_armed = on_armed
        self.neon_lease: NeonLease | None = None

    async def recover(self, attempt_id: str) -> NativeRecovery | None:
        async with self.database.connect() as connection:
            row = (
                (
                    await connection.execute(
                        select(
                            native_attempt.c.id,
                            native_attempt.c.request,
                            native_attempt.c.request_fingerprint,
                            native_attempt.c.terminal,
                        ).where(
                            native_attempt.c.id == UUID(attempt_id),
                            native_attempt.c.terminal_at.is_not(None),
                        )
                    )
                )
                .mappings()
                .one_or_none()
            )
        if row is None or row["terminal"] is None:
            return None
        request = self.restore_request(row)
        document = row["request"]
        return NativeRecovery(
            request,
            document["definition_fingerprint"],
            AgentAttempt(**document["provider_attempt"]),
            terminal_from_json(row["terminal"]),
        )

    def restore_request(self, row: RowMapping) -> NativeRequest:
        value = row["request"]
        if (
            value.get("schema_version") != NATIVE_REQUEST_SCHEMA
            or value.get("route") != self.definition.provider.auth.profile_key
            or value["route"] not in NATIVE_ROUTES
            or value.get("provider") != _provider_binding(self.definition)
            or value["definition_fingerprint"]
            != self.definition.session_fingerprint(self.plan)
            or value["plan_revision"] != self.plan.plan_revision
        ):
            raise NativeDefect("native recovery contract changed")
        request = NativeRequest(
            attempt_id=str(row["id"]),
            permit=self.owner.permit(
                value["operation_id"], value["parent_invocation_id"]
            ),
            scope=value["scope"],
            input_ids=tuple(map(InputId, value["input_ids"])),
            canonical_sections=_sections(value["canonical_sections"]),
            submitted_sections=_sections(value["submitted_sections"]),
            plan=self.plan,
            recovery_policy=value["recovery_policy"],
            deadline_at=None
            if value["deadline_at"] is None
            else datetime.fromisoformat(value["deadline_at"]),
            through_checkpoint=None
            if value["through_checkpoint"] is None
            else Checkpoint(value["through_checkpoint"]),
        )
        if _route_request_fingerprint(request, value) != row["request_fingerprint"]:
            raise NativeDefect("native recovery request bytes changed")
        return request

    async def arm(
        self,
        request: NativeRequest,
        provider_attempt: AgentAttempt,
        *,
        definition_fingerprint: str,
        submitted_request: JsonObject,
    ) -> None:
        if provider_attempt.attempt_id != request.attempt_id:
            raise NativeDefect("prepared provider identity differs from native request")
        await self.owner.require_current(request.permit)
        if not isinstance(self.definition.output, JsonSchemaAgentOutput):
            raise NativeDefect(
                "Jarvis main requires an original structured output contract"
            )
        route = self.definition.provider.auth.profile_key
        if route not in {"personal", "google_neon"}:
            raise NativeDefect("native admission requires a registered stock route")
        document: dict[str, Any] = {
            "schema_version": NATIVE_REQUEST_SCHEMA,
            "route": route,
            "provider": _provider_binding(self.definition),
            "output": {
                "name": self.definition.output.name,
                "schema": thaw_json_value(self.definition.output.schema),
            },
            "definition_fingerprint": definition_fingerprint,
            "provider_attempt": asdict(provider_attempt),
            "submitted_request": thaw_json_value(submitted_request),
            "operation_id": request.permit.operation_id,
            "parent_invocation_id": request.permit.parent_invocation_id,
            "scope": request.scope,
            "input_ids": list(request.input_ids),
            "canonical_sections": _sections_json(request.canonical_sections),
            "submitted_sections": _sections_json(request.submitted_sections),
            "plan_revision": request.plan.plan_revision,
            "recovery_policy": request.recovery_policy,
            "deadline_at": None
            if request.deadline_at is None
            else request.deadline_at.isoformat(),
            "through_checkpoint": request.through_checkpoint,
        }
        canonical_json_bytes(document)
        if route == "google_neon":
            params = submitted_request.get("params")
            root = (
                params.get("threadId") if isinstance(params, FrozenJsonDict) else None
            )
            if self.neon_control is None or not isinstance(root, str) or not root:
                raise NativeDefect("paid native request lacks its control lease")
            document["native_root"] = root
            try:
                self.neon_lease = await self.neon_control.arm(
                    attempt_id=request.attempt_id,
                    owner_epoch=str(request.permit.owner_token),
                    root_thread_id=root,
                    generation=request.attempt_id,
                    on_delivery=lambda turn_id: self._record_neon_delivery(
                        request, turn_id
                    ),
                    on_child=lambda child: self.record_neon_child(request, child),
                )
            except (OSError, NeonControlError) as error:
                raise NeonOpeningUnavailable(
                    "paid native control unavailable"
                ) from error
        async with self.database.begin() as connection:
            await lock_conversation(connection, request.permit.scope_id)
            if (
                await connection.scalar(latest_control(request.permit.scope_id))
                == "pause"
            ):
                raise NativeDefect("native opening lost active owner control")
            admitted = (
                await connection.execute(
                    select(message.c.id)
                    .where(
                        message.c.id.in_(tuple(map(UUID, request.input_ids))),
                        message.c.source_conversation_id == request.permit.scope_id,
                        message.c.role.in_(("owner", "host")),
                        message.c.route_owner == "main",
                        message.c.control_kind.is_(None),
                        message.c.request_state.in_(("pending", "waiting")),
                        message.c.processing_parked_at.is_(None),
                        message.c.native_retry_after.is_(None)
                        | (message.c.native_retry_after <= func.now()),
                        message.c.native_retry_after.is_(None)
                        | (
                            current_native_retry()
                            & (native_retry_pin.is_(None) | (native_retry_pin == route))
                        ),
                    )
                    .order_by(message.c.id)
                    .with_for_update()
                )
            ).all()
            if len(admitted) != len(request.input_ids):
                raise NativeDefect("native input authority is no longer live")
            existing = await connection.scalar(
                select(native_attempt.c.id).where(
                    native_attempt.c.conversation_id == request.permit.scope_id,
                    active_native_attempt,
                )
            )
            if existing is not None:
                raise NativeDefect(
                    "another native attempt still owns this conversation"
                )
            seq = (
                await connection.scalar(
                    select(func.max(native_attempt.c.attempt_seq)).where(
                        native_attempt.c.conversation_id == request.permit.scope_id
                    )
                )
                or 0
            ) + 1
            document["control_sequence"] = (
                await connection.scalar(
                    select(func.max(message.c.control_sequence)).where(
                        message.c.source_conversation_id == request.permit.scope_id
                    )
                )
                or 0
            )
            await connection.execute(
                insert(native_attempt).values(
                    id=UUID(request.attempt_id),
                    conversation_id=request.permit.scope_id,
                    attempt_seq=seq,
                    owner_epoch=str(request.permit.owner_token),
                    memory_admitted=memory_is_admitted(connection),
                    stock_observations_pending=memory_is_admitted(connection),
                    request_fingerprint=_route_request_fingerprint(request, document),
                    request=document,
                    armed_at=datetime.now(UTC),
                    recovery_pending=True,
                )
            )
            if self.on_armed is not None:
                self.on_armed(UUID(request.attempt_id))

    async def close_neon(self, attempt_id: str) -> NeonFirstSampleRefusal | None:
        lease, self.neon_lease = self.neon_lease, None
        if lease is None:
            return None
        try:
            await lease.close()
        except DeploymentOwnershipDefect:
            raise
        except Exception as error:
            LOGGER.warning(
                "paid control ended without proof: attempt=%s type=%s",
                attempt_id,
                type(error).__name__,
            )
            return None
        capacity = lease.capacity
        if capacity is not None:
            await self.owner.require_current(
                self.owner.permit("jarvis-product:" + attempt_id)
            )
            async with self.database.begin() as connection:
                row = await lock_native_attempt(
                    connection,
                    self.owner,
                    attempt_id,
                    native_attempt.c.local_outcome,
                    live=False,
                )
                await connection.execute(
                    update(native_attempt)
                    .where(native_attempt.c.id == row["id"])
                    .values(
                        local_outcome={
                            **(row["local_outcome"] or {}),
                            "neon_capacity": neon_capacity_evidence(
                                capacity.status, capacity.retry_after, datetime.now(UTC)
                            ),
                        }
                    )
                )
        return lease.first_sample_refusal

    async def record_neon_child(
        self, request: NativeRequest, child: NeonChildFacts
    ) -> None:
        await self.owner.require_current(request.permit)
        async with self.database.begin() as connection:
            row = await lock_native_attempt(
                connection,
                self.owner,
                request.attempt_id,
                native_attempt.c.local_outcome,
            )
            local: dict[str, Any] = row["local_outcome"]
            if not local or local.get("neon_may_have_delivered") is None:
                raise NativeDefect("paid child preceded the durable delivery boundary")
            children: dict[str, object] = local.get("neon_children", {})
            facts = {
                "parent_thread_id": child.parent_thread_id,
                "requested_model": self.definition.provider.model_key,
                "model_version": child.model_version,
                "effort": child.effort,
            }
            previous = children.get(child.thread_id)
            if previous == facts:
                return
            if previous is not None:
                raise NativeDefect("paid child changed its observed provider facts")
            await connection.execute(
                update(native_attempt)
                .where(native_attempt.c.id == row["id"])
                .values(
                    local_outcome={
                        **local,
                        "neon_children": {**children, child.thread_id: facts},
                    }
                )
            )

    async def _record_neon_delivery(self, request: NativeRequest, turn_id: str) -> None:
        await self.owner.require_current(request.permit)
        async with self.database.begin() as connection:
            row = await lock_native_attempt(
                connection,
                self.owner,
                request.attempt_id,
                native_attempt.c.local_outcome,
            )
            local: dict[str, Any] = row["local_outcome"] or {
                "terminal": None,
                "control_receipts": {},
                "fence_reason": None,
            }
            if local.get("neon_refusal") is not None:
                raise NativeDefect("paid delivery follows a recorded refusal")
            if local.get("neon_may_have_delivered") is None:
                await connection.execute(
                    update(native_attempt)
                    .where(native_attempt.c.id == row["id"])
                    .values(local_outcome={**local, "neon_may_have_delivered": turn_id})
                )

    async def bind(self, attempt_id: str, native_turn: AgentTurnRef) -> None:
        if (
            native_turn.session_ref.profile_key
            != self.definition.provider.auth.profile_key
            or native_turn.session_ref.backend != self.definition.provider.backend
            or native_turn.session_ref.transport != self.definition.provider.transport
        ):
            raise NativeDefect("native turn binding changed the prepared account")
        binding = _turn_binding(native_turn)
        async with self.database.begin() as connection:
            row = await lock_native_attempt(
                connection,
                self.owner,
                attempt_id,
                native_attempt.c.native_binding,
                native_attempt.c.submission_evidence,
                native_attempt.c.request["provider_attempt"].label("provider_attempt"),
                live=False,
            )
            accepted = _evidence(
                AgentAccepted(AgentAttempt(**row["provider_attempt"]), native_turn)
            )
            if row["native_binding"] is not None and row["native_binding"] != binding:
                raise NativeDefect("native turn binding changed")
            if row["submission_evidence"] not in (None, accepted):
                raise NativeDefect(
                    "native turn contradicts its original submission evidence"
                )
            await connection.execute(
                update(native_attempt)
                .where(native_attempt.c.id == row["id"])
                .values(native_binding=binding, submission_evidence=accepted)
            )

    async def record_invocation(
        self,
        proposal: NativeInvocationProposal,
        *,
        reject_unanswered_replay: bool = False,
    ) -> InvocationRecord:
        arguments = thaw_json_value(proposal.arguments)
        if _contains_nul(arguments):
            raise NativeDefect("native callback evidence contains nul")
        binding = self.plan.catalog_view.binding(proposal.tool_id)
        accepted = proposal.validation_error is None
        request_id = (
            UUID(cast(dict[str, Any], arguments)["request_ref"])
            if accepted
            and binding.spec.effect is ToolEffect.Write
            and str(binding.spec.id) != "memory.save_note"
            else None
        )
        retained = arguments
        if proposal.tool_id == "agent.action":
            body = (
                cast(dict[str, object], arguments).get("arguments")
                if isinstance(arguments, dict)
                else None
            )
            operation = (
                cast(dict[str, object], body).get("operation")
                if isinstance(body, dict)
                else None
            )
            if not isinstance(operation, str) or (
                operation in MCP_CALLBACK_OPERATIONS
                and (
                    not accepted
                    or AgentActionInput.model_validate(body).callback_ref is None
                )
            ):
                # The digest still identifies an exact replay, even for a
                # rejected legacy call that supplied the browser address.
                retained = {"private_input_omitted": True}
        document = {
            "arguments": retained,
            "input_ids": list(proposal.input_ids),
            "through_checkpoint": proposal.through_checkpoint,
        }
        contract = {
            "plan_revision": proposal.plan_revision,
            "tool_contract_revision": proposal.tool_contract_revision,
            "implementation_revision": proposal.implementation_revision,
            "policy_revision": proposal.policy_revision,
            "effect": binding.spec.effect.value,
        }
        async with self.database.begin() as connection:
            await lock_conversation(connection, self.owner.scope_id)
            live = None
            if request_id is not None:
                live = await connection.scalar(
                    select(
                        live_waking_input
                        & (message.c.source_conversation_id == self.owner.scope_id)
                    )
                    .where(message.c.id == request_id)
                    .with_for_update()
                )
            await lock_native_attempt(connection, self.owner, proposal.attempt_id)
            old = (
                (
                    await connection.execute(
                        select(native_invocation)
                        .where(
                            native_invocation.c.attempt_id == UUID(proposal.attempt_id),
                            native_invocation.c.native_call_id == proposal.call_id,
                        )
                        .with_for_update()
                    )
                )
                .mappings()
                .one_or_none()
            )
            if old is not None:
                if (
                    old["proposal_digest"] != proposal.proposal_digest
                    or old["proposal"]["arguments"] not in (retained, arguments)
                    or old["frozen_contract"] != contract
                    or old["validation_error"]
                    != (
                        None
                        if accepted
                        else asdict(cast(NativeRejected, proposal.validation_error))
                    )
                ):
                    raise NativeDefect("native callback identity changed")
                if reject_unanswered_replay and old["reply_receipt"] is None:
                    raise NativeDefect("tool call may have acted")
                original = replace(
                    proposal,
                    input_ids=tuple(
                        InputId(value) for value in old["proposal"]["input_ids"]
                    ),
                    through_checkpoint=(
                        Checkpoint(old["proposal"]["through_checkpoint"])
                        if old["proposal"]["through_checkpoint"] is not None
                        else None
                    ),
                )
                return InvocationRecord(
                    str(old["id"]),
                    old["ordinal"],
                    original,
                    await self._reply(connection, old),
                )
            if request_id is not None:
                delivered = await connection.scalar(
                    select(native_input_delivery.c.message_id).where(
                        native_input_delivery.c.attempt_id == UUID(proposal.attempt_id),
                        native_input_delivery.c.message_id == request_id,
                        proven_native_delivery,
                    )
                )
                if (
                    not live
                    or str(request_id) not in proposal.input_ids
                    or delivered is None
                ):
                    raise NativeDefect(
                        "accepted Write request_ref has no live delivered input"
                    )
            ordinal = (
                await connection.scalar(
                    select(func.max(native_invocation.c.ordinal)).where(
                        native_invocation.c.attempt_id == UUID(proposal.attempt_id)
                    )
                )
                or 0
            ) + 1
            identifier = uuid4()
            await connection.execute(
                insert(native_invocation).values(
                    id=identifier,
                    attempt_id=UUID(proposal.attempt_id),
                    ordinal=ordinal,
                    native_call_id=proposal.call_id,
                    request_message_id=request_id,
                    tool_id=str(proposal.tool_id),
                    proposal_digest=proposal.proposal_digest,
                    proposal=document,
                    frozen_contract=contract,
                    validation="accepted" if accepted else "rejected",
                    validation_error=None
                    if accepted
                    else asdict(cast(NativeRejected, proposal.validation_error)),
                )
            )
        await self.memory.publish()
        return InvocationRecord(str(identifier), ordinal, proposal, None)

    async def _reply(
        self, connection: AsyncConnection, row: RowMapping
    ) -> NativeReply | None:
        value = row["reply_receipt"]
        if value is None:
            return None
        if value["type"] == "tool_result_ref":
            if row["action_id"] is not None:
                result = await recorded_action_result(connection, row["action_id"])
            else:
                result = await connection.scalar(
                    select(read_position.c.result).where(
                        read_position.c.position == row["read_position"]
                    )
                )
            if result is None:
                raise NativeDefect("callback result reference has no recorded result")
            dispatch = DispatchCompleted(
                cast(ToolResult, result),
                value["wire_text"],
                HostRef(value["host_ref"])
                if value.get("host_ref") is not None
                else None,
            )
        elif value["type"] == "local_result":
            dispatch = DispatchCompleted(
                value["result"],
                value["wire_text"],
                HostRef(value["host_ref"])
                if value.get("host_ref") is not None
                else None,
            )
        elif value["type"] in {"pending_action", "recovery_required"}:
            dispatch = DispatchSuspended(
                HostRef(str(row["action_id"])), WaitingFor(value["waiting_for"])
            )
        elif value.get("kind") == "host":
            dispatch = DispatchCompleted(
                value["rejection"],
                value["wire_text"],
                HostRef(value["host_ref"]) if value["host_ref"] else None,
            )
        else:
            dispatch = NativeRejected(value["code"], value["text"])
        return NativeReply(value["wire_text"], value["success"], dispatch)

    async def record_reply(self, invocation_id: str, receipt: NativeReply) -> None:
        async with self.database.begin() as connection:
            invocation = UUID(invocation_id)
            attempt_id = (
                await connection.execute(
                    select(native_invocation.c.attempt_id).where(
                        native_invocation.c.id == invocation
                    )
                )
            ).scalar_one()
            await lock_native_attempt(
                connection, self.owner, str(attempt_id), live=False
            )
            row = (
                (
                    await connection.execute(
                        select(
                            native_invocation.c.tool_id,
                            native_invocation.c.action_id,
                            native_invocation.c.reply_receipt,
                        )
                        .where(native_invocation.c.id == invocation)
                        .with_for_update()
                    )
                )
                .mappings()
                .one()
            )
            if (
                row["reply_receipt"] is not None
                and row["reply_receipt"]["type"] == "local_result"
            ):
                if await self._reply(connection, row) != receipt:
                    raise NativeDefect(
                        "callback reply changed after durable acceptance"
                    )
                return
            result = receipt.result
            value: dict[str, object] = {
                "wire_text": receipt.text,
                "success": receipt.success,
            }
            links: dict[str, object] = {}
            if isinstance(result, NativeRejected):
                value.update(type="rejected", code=result.code, text=result.text)
            elif isinstance(result, DispatchSuspended):
                links["action_id"] = UUID(str(result.host_ref))
                value.update(
                    type="pending_action"
                    if result.waiting_for is WaitingFor.user
                    else "recovery_required",
                    waiting_for=result.waiting_for.value,
                )
            elif (
                isinstance(result.result.get("error"), dict)
                and result.result["error"].get("type") == "HostRejected"
            ):
                value.update(
                    type="rejected",
                    kind="host",
                    rejection=result.result,
                    host_ref=None if result.host_ref is None else str(result.host_ref),
                )
            elif (
                row["tool_id"] == "memory.save_note"
                and result.result["type"] == "Failure"
                and result.result["error"].get("code") == "unavailable"
            ):
                # The observed reply is immutable even if the save settles later.
                # The deadline can expire before the position is created.
                links["read_position"] = (
                    select(read_position.c.position)
                    .where(
                        read_position.c.position == "native-invocation:" + invocation_id
                    )
                    .scalar_subquery()
                )
                value.update(type="local_result", result=result.result, host_ref=None)
            elif row["tool_id"] == "web.search" and result.result == {
                "type": "Failure",
                "error": {"type": "InvalidCursor"},
            }:
                value.update(type="local_result", result=result.result, host_ref=None)
            elif (
                result.host_ref is None
                and result.result["type"] == "Failure"
                and (
                    row["tool_id"] in WRITE_TOOL_IDS
                    or (
                        row["tool_id"] in AGENT_WRITE_IDS
                        and result.result["error"].get("type") == "AgentFailure"
                        and result.result["error"].get("dispatch") == "not_sent"
                    )
                )
            ):
                # Preparation and placement can refuse before an action exists.
                value.update(type="local_result", result=result.result, host_ref=None)
            elif result.host_ref is not None:
                reference = str(result.host_ref)
                if reference.startswith("native-invocation:"):
                    recorded = await connection.scalar(
                        select(read_position.c.result).where(
                            read_position.c.position == reference
                        )
                    )
                    if recorded != result.result:
                        raise NativeDefect(
                            "replayed read differs from its original recorder result"
                        )
                    links["read_position"] = reference
                else:
                    identifier = UUID(reference)
                    recorded = await recorded_action_result(connection, identifier)
                    if (
                        result.result["type"] == "Failure"
                        and result.result["error"].get("type")
                        == "WorkspaceWriteFailure"
                        and result.result["error"].get("known_no_effect") is False
                        and row["action_id"] == identifier
                    ):
                        # A late ack advances the action beyond this observation.
                        if recorded != result.result:
                            recorded = await published_workspace_uncertainty(
                                connection, identifier, self.owner.scope_id
                            )
                            if recorded != result.result:
                                raise NativeDefect(
                                    "workspace uncertainty differs from its receipt"
                                )
                        value.update(
                            type="local_result", result=recorded, host_ref=reference
                        )
                    if recorded != result.result:
                        raise NativeDefect(
                            "replayed action differs from its original recorder result"
                        )
                    links["action_id"] = identifier
                if value.get("type") != "local_result":
                    value.update(
                        type="tool_result_ref", result_ref=reference, host_ref=reference
                    )
            else:
                position = "native-invocation:" + invocation_id
                recorded = await connection.scalar(
                    select(read_position.c.result).where(
                        read_position.c.position == position
                    )
                )
                if recorded == result.result:
                    links["read_position"] = position
                    value.update(type="tool_result_ref", result_ref=position)
                else:
                    # Host rejections do not enter the executor or create an action.
                    value.update(
                        type="rejected", code="invalid_arguments", text=receipt.text
                    )
            if row["reply_receipt"] is not None:
                if row["reply_receipt"] != value:
                    raise NativeDefect(
                        "callback reply changed after durable acceptance"
                    )
                return
            await connection.execute(
                update(native_invocation)
                .where(native_invocation.c.id == invocation)
                .values(
                    **links, reply_receipt=value, reply_recorded_at=datetime.now(UTC)
                )
            )

        await self.memory.publish()

    async def record_delivery(self, delivery: NativeDelivery) -> None:
        evidence = None if delivery.evidence is None else _evidence(delivery.evidence)
        if (delivery.state == "prepared") != (evidence is None):
            raise NativeDefect("native delivery state requires its original evidence")
        async with self.database.begin() as connection:
            row = await lock_native_attempt(
                connection,
                self.owner,
                delivery.attempt_id,
                native_attempt.c.native_binding,
                native_attempt.c.request["provider_attempt"].label("provider_attempt"),
                live=delivery.state == "prepared",
            )
            if evidence is not None and (
                evidence.get("turn") not in (None, row["native_binding"])
                or (
                    "input_id" in evidence
                    and evidence["input_id"] != delivery.delivery_id
                )
                or (
                    "attempt" in evidence
                    and evidence["attempt"] != row["provider_attempt"]
                )
            ):
                raise NativeDefect(
                    "native delivery evidence changed its original identity"
                )
            for input_id in delivery.input_ids:
                old = (
                    (
                        await connection.execute(
                            select(native_input_delivery)
                            .where(
                                native_input_delivery.c.attempt_id
                                == UUID(delivery.attempt_id),
                                native_input_delivery.c.message_id == UUID(input_id),
                            )
                            .with_for_update()
                        )
                    )
                    .mappings()
                    .one_or_none()
                )
                if old is None:
                    if delivery.state != "prepared":
                        raise NativeDefect(
                            "native delivery lacks an original prepared input"
                        )
                    admitted = await connection.scalar(
                        select(message.c.request_state)
                        .where(
                            message.c.id == UUID(input_id),
                            message.c.source_conversation_id == self.owner.scope_id,
                            message.c.role.in_(("owner", "host")),
                            message.c.control_kind.is_(None),
                            message.c.processing_parked_at.is_(None),
                            message.c.native_retry_after.is_(None)
                            if delivery.mode == "steer"
                            else (
                                message.c.native_retry_after.is_(None)
                                | (message.c.native_retry_after <= func.now())
                            ),
                        )
                        .with_for_update()
                    )
                    if admitted not in {"pending", "waiting"}:
                        raise NativeDefect("native delivery is no longer eligible")
                    ordinal = (
                        await connection.scalar(
                            select(func.max(native_input_delivery.c.ordinal)).where(
                                native_input_delivery.c.attempt_id
                                == UUID(delivery.attempt_id)
                            )
                        )
                        or 0
                    ) + 1
                    await connection.execute(
                        insert(native_input_delivery).values(
                            attempt_id=UUID(delivery.attempt_id),
                            message_id=UUID(input_id),
                            ordinal=ordinal,
                            delivery_id=delivery.delivery_id,
                            mode=delivery.mode,
                            was_waking=admitted == "pending",
                            state=delivery.state,
                            provider_evidence=evidence,
                        )
                    )
                else:
                    if (
                        old["delivery_id"] != delivery.delivery_id
                        or old["mode"] != delivery.mode
                    ):
                        raise NativeDefect("native input delivery identity changed")
                    if old["state"] in {"recorded", "rejected"}:
                        if (
                            old["state"] != delivery.state
                            or old["provider_evidence"] != evidence
                        ):
                            raise NativeDefect("final input delivery evidence changed")
                        continue
                    await connection.execute(
                        update(native_input_delivery)
                        .where(
                            native_input_delivery.c.attempt_id == old["attempt_id"],
                            native_input_delivery.c.message_id == old["message_id"],
                        )
                        .values(
                            state=delivery.state,
                            provider_evidence=evidence,
                            updated_at=datetime.now(UTC),
                        )
                    )

    async def record_outcome(
        self,
        attempt_id: str,
        evidence: AgentSubmission | AgentTerminal | AgentControlReceipt,
    ) -> None:
        async with self.database.begin() as connection:
            column = "submission_evidence"
            if isinstance(evidence, AgentControlReceipt):
                column = "local_outcome"
            elif isinstance(evidence, AgentTerminal):
                column = (
                    "terminal"
                    if isinstance(evidence.evidence, NativeTerminalEvidence)
                    else "local_outcome"
                )
            row = await lock_native_attempt(
                connection,
                self.owner,
                attempt_id,
                native_attempt.c.request["provider_attempt"].label("provider_attempt"),
                native_attempt.c.native_binding,
                native_attempt.c[column],
                live=False,
            )
            prepared = AgentAttempt(**row["provider_attempt"])
            if isinstance(evidence, AgentControlReceipt):
                local: dict[str, Any] = row["local_outcome"] or {
                    "terminal": None,
                    "control_receipts": {},
                    "fence_reason": None,
                }
                value = _evidence(evidence)
                previous = local["control_receipts"].get(evidence.request_id)
                if previous is not None and previous != value:
                    raise NativeDefect("native control receipt identity changed")
                await connection.execute(
                    update(native_attempt)
                    .where(native_attempt.c.id == row["id"])
                    .values(
                        local_outcome={
                            **local,
                            "control_receipts": {
                                **local["control_receipts"],
                                evidence.request_id: value,
                            },
                        },
                    )
                )
                return
            if isinstance(evidence, AgentTerminal):
                value = terminal_to_json(evidence)
                if isinstance(evidence.evidence, NativeTerminalEvidence):
                    ref = evidence.evidence.native_ref
                    if (
                        evidence.evidence.attempt != prepared
                        or not isinstance(ref, AgentTurnRef)
                        or ref.session_ref.profile_key
                        != self.definition.provider.auth.profile_key
                        or ref.session_ref.backend != self.definition.provider.backend
                        or ref.session_ref.transport
                        != self.definition.provider.transport
                    ):
                        raise NativeDefect(
                            "native terminal changed the prepared attempt or account"
                        )
                    binding = _turn_binding(ref)
                    if row["native_binding"] not in (None, binding):
                        raise NativeDefect(
                            "native terminal changed the original binding"
                        )
                    changes: dict[str, Any] = {
                        column: value,
                        "terminal_at": datetime.now(UTC),
                        "native_binding": binding,
                    }
                else:
                    local = cast(
                        dict[str, Any],
                        row["local_outcome"]
                        or {
                            "terminal": None,
                            "control_receipts": {},
                            "fence_reason": None,
                        },
                    )
                    if local["terminal"] is not None:
                        if local["terminal"] != value:
                            raise NativeDefect("local terminal evidence changed")
                        return
                    changes = {column: {**local, "terminal": value}}
            else:
                if evidence.attempt != prepared:
                    raise NativeDefect("submission evidence belongs to another attempt")
                value = _evidence(evidence)
                changes = {column: value}
                if isinstance(evidence, AgentNotSubmitted | AgentSubmissionRejected):
                    changes["fenced_at"] = datetime.now(UTC)
            if column != "local_outcome" and row[column] is not None:
                if row[column] != value:
                    raise NativeDefect("native outcome evidence changed")
                return
            await connection.execute(
                update(native_attempt)
                .where(native_attempt.c.id == row["id"])
                .values(**changes)
            )

    async def record_protocol_fault(
        self,
        attempt_id: str,
        reason: Literal["native_protocol_fault", "NativeSubmissionConflict"],
        seal: AgentTerminal | None,
    ) -> None:
        """Quarantine the fault and preserve its original seal in one commit."""
        if self.neon_lease is not None:
            self.neon_lease.request_disarm()
        async with self.database.begin() as connection:
            row = await lock_native_attempt(
                connection,
                self.owner,
                attempt_id,
                native_attempt.c.local_outcome,
                native_attempt.c.terminal,
                native_attempt.c.request["provider_attempt"].label("provider_attempt"),
                live=False,
            )
            local: dict[str, Any] = row["local_outcome"] or {
                "terminal": None,
                "control_receipts": {},
            }
            changes: dict[str, Any] = {
                "fenced_at": func.coalesce(native_attempt.c.fenced_at, func.now()),
                "local_outcome": {
                    **local,
                    "fence_reason": (
                        "NativeSubmissionConflict"
                        if local.get("fence_reason") == "NativeSubmissionConflict"
                        else reason
                    ),
                },
            }
            if seal is not None:
                if not isinstance(seal.evidence, NativeTerminalEvidence) or (
                    seal.evidence.attempt != AgentAttempt(**row["provider_attempt"])
                ):
                    raise NativeDefect("conflicting seal belongs to another attempt")
                value = terminal_to_json(seal)
                if row["terminal"] is not None and row["terminal"] != value:
                    raise NativeDefect("original conflicting seal changed")
                if row["terminal"] is None:
                    changes.update(terminal=value, terminal_at=func.now())
            await connection.execute(
                update(native_attempt)
                .where(native_attempt.c.id == UUID(attempt_id))
                .values(**changes)
            )

    async def fence(self, attempt_id: str, reason: str) -> None:
        if self.neon_lease is not None:
            self.neon_lease.request_disarm()
        async with self.database.begin() as connection:
            row = await lock_native_attempt(
                connection,
                self.owner,
                attempt_id,
                native_attempt.c.local_outcome,
                live=False,
            )
            local: dict[str, Any] = row["local_outcome"] or {
                "terminal": None,
                "control_receipts": {},
                "fence_reason": None,
            }
            await connection.execute(
                update(native_attempt)
                .where(native_attempt.c.id == row["id"])
                .values(
                    fenced_at=row["fenced_at"] or datetime.now(UTC),
                    local_outcome={
                        **local,
                        "fence_reason": (
                            "native_protocol_fault"
                            if reason == "native_protocol_fault"
                            and local["fence_reason"] != "NativeSubmissionConflict"
                            else local["fence_reason"] or reason
                        ),
                    },
                )
            )


async def lock_native_attempt(
    connection: AsyncConnection,
    owner: JarvisOwner,
    attempt_id: str,
    *evidence_columns: ColumnElement[Any],
    live: bool = True,
) -> RowMapping:
    """Lock the conversation, then its attempt, and require the same scope.

    Return id, conversation_id, owner_epoch, fenced_at, terminal_at, settled
    and the supplied evidence columns under their SQL labels. Live callbacks
    require an unpaused, unfenced, unsealed, unsettled attempt at the current
    epoch. With live=False, the caller decides which row states admit its write.
    """
    await lock_conversation(connection, owner.scope_id)
    row = (
        (
            await connection.execute(
                select(
                    native_attempt.c.id,
                    native_attempt.c.conversation_id,
                    native_attempt.c.owner_epoch,
                    native_attempt.c.fenced_at,
                    native_attempt.c.terminal_at,
                    native_attempt.c.product_outcome.is_not(None).label("settled"),
                    *evidence_columns,
                )
                .where(native_attempt.c.id == UUID(attempt_id))
                .with_for_update()
            )
        )
        .mappings()
        .one()
    )
    if row["conversation_id"] != owner.scope_id:
        raise NativeDefect("native attempt is outside this conversation")
    if live and (
        await connection.scalar(latest_control(owner.scope_id)) == "pause"
        or row["fenced_at"] is not None
        or row["terminal_at"] is not None
        or row["settled"]
        or row["owner_epoch"] != str(owner.token)
    ):
        raise NativeDefect("native attempt authority is stale")
    return row


def dispatch_reply(
    result: DispatchCompleted | DispatchSuspended | NativeRejected,
) -> NativeReply:
    if isinstance(result, DispatchCompleted):
        return NativeReply(
            result.model_text, result.result["type"] == "Success", result
        )
    if isinstance(result, DispatchSuspended):
        value = {
            "type": "pending_action",
            "action_ref": str(result.host_ref),
            "waiting_for": result.waiting_for.value,
        }
        return NativeReply(canonical_json_bytes(value).decode(), True, result)
    return NativeReply(result.text, False, result)


def _evidence(value: object) -> dict[str, object]:
    if isinstance(value, AgentTerminal):
        return terminal_to_json(value)
    if not is_dataclass(value) or isinstance(value, type):
        raise NativeDefect("native evidence must be a typed provider value")
    document = {
        item.name: getattr(value, item.name)
        for item in fields(value)
        if item.name != "turn"
    }
    attempt = getattr(value, "attempt", None)
    if attempt is not None:
        document["attempt"] = asdict(attempt)
    turn = getattr(value, "turn", None)
    if turn is not None:
        document["turn"] = {
            "session_ref": thaw_json_value(ref_to_json(turn.session_ref)),
            "native_turn_id": turn.native_turn_id,
        }
    document["type"] = type(value).__name__
    return cast(dict[str, object], document)
