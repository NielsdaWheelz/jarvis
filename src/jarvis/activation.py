"""Stopped release authority and the activation findings consumed by deployment."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Annotated, Literal, Self
from uuid import UUID

from llm_tools import FrozenToolPlan
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, or_, select

from jarvis.actions import ActionPersistenceDefect, ActionStore, archived_worker_action
from jarvis.db import action, home_notice, message
from jarvis.native_cutover import (
    MaintenanceWork,
    NativeActivationDefect,
    OwnerControl,
    require_native_data,
    require_native_files,
)
from jarvis.ownership import Database
from jarvis.settings import Settings
from jarvis.write_dispatch import RECOVERABLE_ACTION_IDS, require_current_action_binding

type AuthorityArea = Literal[
    "gmail",
    "calendar",
    "attachments",
    "worker",
    "events",
    "owner",
    "database",
    "native",
    "memory",
    "notice",
]
type AuthorityIdentity = Annotated[str, Field(min_length=1, max_length=1024)]
_ACK_PENDING = action.c.result["ack_pending"].as_boolean().is_(True)


class MaintenanceAuthority(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    authority_changes: frozenset[AuthorityArea]
    source_scope: AuthorityIdentity | None = None
    gmail_source_account: AuthorityIdentity | None = None
    gmail_candidate_account: AuthorityIdentity | None = None

    @model_validator(mode="after")
    def require_paired_gmail_evidence(self) -> Self:
        if (self.gmail_source_account is None) != (
            self.gmail_candidate_account is None
        ):
            raise ValueError(
                "verify both gmail accounts or mark their authority unproved"
            )
        return self


@dataclass(frozen=True, slots=True)
class ActivationFinding:
    id: UUID | str | None
    status: str
    tool: str | None
    verdict: str
    detail: str
    source_start_safe: bool = False


@dataclass(frozen=True, slots=True)
class ActivationCheck:
    control: OwnerControl | None
    findings: tuple[ActivationFinding, ...]

    @property
    def passed(self) -> bool:
        return all(item.verdict == "compatible" for item in self.findings)

    def as_json(self) -> dict[str, object]:
        return asdict(self) | {"outcome": "compatible" if self.passed else "blocked"}


async def quiet_source_start(
    database: Database,
    work: MaintenanceWork,
    authority: MaintenanceAuthority,
    scope: str,
) -> bool:
    """A target-only failure can return to a source with no startup effect to enter."""
    if (
        work.control is None
        or (work.pending and work.control.kind != "pause")
        or work.unsettled
        or work.home_commands
        or authority.source_scope not in (None, scope)
        or authority.authority_changes.intersection({"owner", "database"})
    ):
        return False
    async with database.connect() as connection:
        blocker = await connection.scalar(
            select(action.c.id)
            .join(message, message.c.id == action.c.origin_message_id)
            .where(
                or_(
                    action.c.status.in_(("queued", "executing", "uncertain")),
                    _ACK_PENDING,
                    and_(
                        action.c.status == "awaiting_approval",
                        or_(
                            message.c.source_conversation_id != scope,
                            message.c.request_state.is_distinct_from("waiting"),
                            message.c.wait_reason.is_distinct_from("approval"),
                        ),
                    ),
                )
            )
            .limit(1)
        )
    return blocker is None


async def activation_prerequisites(
    database: Database,
    settings: Settings,
    work: MaintenanceWork,
    authority: MaintenanceAuthority | None,
) -> tuple[ActivationFinding, ...]:
    if work.control is None or work.control.kind not in {"pause", "resume"}:
        return (
            ActivationFinding(
                work.control.id if work.control else None,
                "control",
                None,
                "uninitialized",
                "source canonical pause or resume is missing",
            ),
        )
    if authority is not None and authority.source_scope not in (
        None,
        settings.owner_scope,
    ):
        # Changing the active owner's scope requires its own admission contract.
        return (
            ActivationFinding(
                work.control.id,
                "control",
                None,
                "authority_changed",
                "selected owner scope differs from the staged owner scope",
            ),
        )
    try:
        require_native_files(settings.runtime_state_directory)
        await require_native_data(database, conversation_id=settings.owner_scope)
    except NativeActivationDefect as error:
        return (
            ActivationFinding(
                error.identifier,
                "native",
                None,
                "native_contract",
                str(error),
            ),
        )
    except RuntimeError as error:
        return (
            ActivationFinding(
                None,
                "native",
                None,
                "native_contract",
                str(error),
            ),
        )
    incompatible = [
        ActivationFinding(
            identifier,
            "home_filing",
            "nexus.library.place",
            "authority_changed",
            "pending Home filing requires its original account and curation grant",
        )
        for identifier, scope, account in work.home_commands
        if scope != settings.owner_scope
        or account != settings.nexus_library_account_id
        or settings.nexus_library_tier != "curate"
    ]
    if incompatible:
        return tuple(incompatible)
    if authority is not None and authority.authority_changes.intersection(
        {"owner", "database", "native", "memory"}
    ):
        affected = work.resumable or work.unsettled
        if affected:
            return tuple(
                ActivationFinding(
                    identifier,
                    "request_or_attempt",
                    None,
                    "authority_changed",
                    "pending work belongs to the selected authority",
                )
                for identifier in affected
            )
    if authority is not None and "notice" in authority.authority_changes:
        async with database.connect() as connection:
            pending = await connection.scalar(
                select(home_notice.c.id)
                .where(home_notice.c.provider_id.is_(None))
                .order_by(home_notice.c.created_at, home_notice.c.id)
                .limit(1)
            )
        if pending is not None:
            return (
                ActivationFinding(
                    pending,
                    "pending_notice",
                    None,
                    "authority_changed",
                    "pending notice requires delivery under the original authority",
                ),
            )
    return ()


async def action_activation_verdicts(
    actions: ActionStore,
    plan: FrozenToolPlan,
    *,
    source_conversation_id: str,
    cleared_old_mail: frozenset[UUID],
    authority: MaintenanceAuthority | None,
    work: MaintenanceWork,
) -> tuple[ActivationFinding, ...]:
    async with actions.engine.connect() as connection:
        unfinished = (
            await connection.execute(
                select(
                    action.c.id,
                    action.c.status,
                    _ACK_PENDING.label("ack_pending"),
                    action.c.tool_name,
                    message.c.source_conversation_id,
                    message.c.request_state,
                    message.c.wait_reason,
                )
                .join(message, message.c.id == action.c.origin_message_id)
                .where(
                    or_(
                        action.c.status.in_(
                            ("queued", "awaiting_approval", "executing", "uncertain")
                        ),
                        _ACK_PENDING,
                    )
                )
                .order_by(action.c.created_at, action.c.id)
            )
        ).all()
    retired = await actions.unreported_terminal(
        source_conversation_id=source_conversation_id,
        limit=100,
        retired_only=True,
    )
    verdicts = [
        ActivationFinding(
            item.id,
            item.status,
            str(item.tool_name),
            "retired_pending_events",
            "publish the original action outcome under the selected release",
        )
        for item in retired
    ]
    reported = {item.id for item in retired}
    source_paused = work.control is not None and work.control.kind == "pause"
    quiet_approval_waits = (
        not work.pending
        and not work.unsettled
        and not any(
            row.status in {"queued", "executing"} or row.ack_pending
            for row in unfinished
        )
    )
    changes: frozenset[AuthorityArea] = (
        authority.authority_changes if authority is not None else frozenset()
    )
    for (
        identifier,
        status,
        _,
        tool,
        origin_scope,
        request_state,
        wait_reason,
    ) in unfinished:
        if identifier in reported:
            continue
        proof = False
        if origin_scope != source_conversation_id and status != "uncertain":
            verdict = "foreign_scope"
            detail = "executable action belongs to another owner scope"
        elif status == "uncertain" and identifier in cleared_old_mail:
            verdict = "compatible"
            detail = "terminal historical uncertainty retains its exact cut receipt"
        else:
            try:
                stored = await actions.get(identifier)
                if stored is None:
                    raise ActionPersistenceDefect("action is absent")
            except ActionPersistenceDefect:
                verdict = "does_not_load"
                detail = "stored action cannot be validated by this release"
            else:
                proof = status != "executing" and (
                    source_paused
                    or (
                        quiet_approval_waits
                        and status == "awaiting_approval"
                        and request_state == "waiting"
                        and wait_reason == "approval"
                    )
                )
                if stored.workspace_effect is not None:
                    verdict = "compatible"
                    detail = (
                        "startup settles the frozen google position from local evidence"
                    )
                    proof = False
                elif status == "uncertain":
                    proof = False
                    if archived_worker_action(stored):
                        verdict = "compatible"
                        detail = "terminal historical uncertainty remains recorded"
                    else:
                        verdict = "uncertain"
                        detail = "outcome unknown; use the original reconciliation"
                else:
                    try:
                        require_current_action_binding(stored, plan)
                    except RuntimeError:
                        verdict = "binding"
                        detail = (
                            "stored action does not validate against the staged binding"
                        )
                    else:
                        namespace = tool.partition(".")[0]
                        area = {"agent": "worker", "attachment": "attachments"}.get(
                            namespace, namespace
                        )
                        if area in changes or changes.intersection(
                            {"owner", "database"}
                        ):
                            verdict = "authority_changed"
                            detail = (
                                f"the staged {area} authority differs "
                                "from the selected release"
                            )
                        elif status == "executing":
                            if stored.tool_name in RECOVERABLE_ACTION_IDS:
                                verdict = "compatible"
                                detail = (
                                    "startup can reconcile the original executor entry"
                                )
                            else:
                                verdict = "in_flight"
                                detail = (
                                    "this release lacks the original recovery procedure"
                                )
                        else:
                            verdict = "compatible"
                            detail = (
                                "stored commitment can retain its original authority"
                            )
        verdicts.append(
            ActivationFinding(identifier, status, tool, verdict, detail, proof)
        )
    return tuple(verdicts)
