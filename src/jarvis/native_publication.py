"""Project admitted native commentary and final responses into conversation history."""

from __future__ import annotations

import json
import logging
from asyncio import to_thread
from datetime import UTC, datetime
from hashlib import sha256
from typing import TYPE_CHECKING, cast
from uuid import UUID, uuid4, uuid5

from llm_agent_kernel import NativeDefect
from llm_tools import canonical_json_bytes
from pydantic import ValidationError
from sqlalchemy import RowMapping, String, bindparam, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql.selectable import CTE

from jarvis.actions import ActionPersistenceDefect
from jarvis.citation_sources import bind_sources
from jarvis.db import (
    action,
    message,
    native_input_delivery,
    native_invocation,
    proven_native_delivery,
    workspace_approval,
)
from jarvis.home_notices import enqueue_notice
from jarvis.home_pages import DEFAULT_EXPORT, HomePages
from jarvis.home_reads import draft_for_request, reference_context
from jarvis.home_refs import SourceRef, TodoRef, ViewRef
from jarvis.mail_revisions import VerifiedWorkspaceDraft, read_verified_compose
from jarvis.messages import (
    MAX_TRACE_BYTES,
    cancel_unentered_actions,
    causal_component_ids,
)
from jarvis.native_journal import lock_native_attempt
from jarvis.native_protocol import (
    Answered,
    ExternalReconciliationWait,
    InputDisposition,
    InputWait,
    JarvisNativeMessage,
    JarvisTerminal,
    Partial,
    Presentation,
    Progress,
    RenderedTerminal,
    Silent,
    WorkspaceApprovalWait,
)
from jarvis.ownership import memory_is_admitted
from jarvis.work_tools import WORK_CREATE_SPEC
from jarvis.workspace_waits import (
    has_deferred_workspace_approval,
    resolve_workspace_approval_wait,
)
from jarvis.write_tools import WORKSPACE_MAIL_IMPLEMENTATION

if TYPE_CHECKING:
    from provider_runtime.agent_runtime import AgentMessage

    from jarvis.admission import JarvisOwner
    from jarvis.workspace_host import WorkspaceHost

LOGGER = logging.getLogger(__name__)


class NativeContentDefect(NativeDefect):
    """A well-formed final response contradicts its delivered inputs or actions."""


def _request_ancestors(scope: str, attempt_id: UUID, stopping: tuple[UUID, ...]) -> CTE:
    """Keep each proven delivery attached to its unstopped, owner-scoped path."""
    eligible = (
        (message.c.source_conversation_id == scope)
        & message.c.request_state.in_(("pending", "waiting", "completed"))
        & message.c.control_kind.is_(None)
    )
    if stopping:
        eligible &= message.c.id.not_in(stopping)
    ancestors = (
        select(
            message.c.id,
            message.c.parent_request_id,
            native_input_delivery.c.message_id.label("input_id"),
        )
        .join(native_input_delivery, native_input_delivery.c.message_id == message.c.id)
        .where(
            eligible,
            native_input_delivery.c.attempt_id == attempt_id,
            proven_native_delivery,
        )
        .cte("ancestors", recursive=True)
    )
    return ancestors.union(
        select(message.c.id, message.c.parent_request_id, ancestors.c.input_id)
        .join(ancestors, message.c.id == ancestors.c.parent_request_id)
        .where(eligible)
    )


async def _created_work(
    connection: AsyncConnection, request_id: UUID, item_id: UUID
) -> bool:
    return (
        await connection.scalar(
            select(action.c.id).where(
                action.c.id == item_id,
                action.c.origin_message_id == request_id,
                action.c.tool_name == str(WORK_CREATE_SPEC.id),
                action.c.status == "succeeded",
                action.c.result.contains(
                    {
                        "type": "Success",
                        "value": {"id": str(item_id), "operation": "created"},
                    }
                ),
            )
        )
    ) is not None


async def _delivery_home(
    connection: AsyncConnection,
    scope: str,
    attempt_id: UUID,
    present: Presentation | None,
    artifact_links: list[ViewRef],
    stopping: tuple[UUID, ...] = (),
    *,
    drive_subject: str | None = None,
    source_bound: bool = False,
) -> dict[str, object]:
    refs = artifact_links
    if present is not None and isinstance(present.ref, ViewRef):
        refs = [*refs, present.ref]
    admitted: list[ViewRef] = []
    if refs:
        catalog = await to_thread(HomePages(DEFAULT_EXPORT).snapshot)
        for ref in dict.fromkeys(refs):
            if catalog.view(ref.slug, ref.rev) is None:
                LOGGER.warning(
                    "native artifact link omitted: attempt=%s slug=%s rev=%s "
                    "reason=unpublished",
                    attempt_id,
                    ref.slug,
                    ref.rev,
                )
            else:
                admitted.append(ref)
    home: dict[str, object] = {
        "artifact_links": [ref.model_dump(mode="json") for ref in admitted]
    }
    if present is None:
        return home
    ancestors = _request_ancestors(scope, attempt_id, stopping)
    request = (
        (
            await connection.execute(
                select(message.c.id, message.c.home)
                .join(ancestors, ancestors.c.id == message.c.id)
                .where(
                    message.c.id == UUID(present.request_id),
                    message.c.role == "owner",
                    message.c.source == "web",
                )
            )
        )
        .mappings()
        .one_or_none()
    )
    if request is None:
        reason = "unproven_lineage"
    else:
        if isinstance(present.ref, SourceRef):
            available = source_bound
        elif isinstance(present.ref, ViewRef):
            available = present.ref in admitted
        elif isinstance(present.ref, TodoRef):
            context = cast(dict[str, object], request["home"] or {})
            available = context.get("ref") == present.ref.model_dump(
                mode="json"
            ) or await _created_work(
                connection, UUID(present.request_id), UUID(present.ref.id)
            )
        else:
            available = (
                await reference_context(
                    connection,
                    scope,
                    present.ref.model_dump(mode="json"),
                    DEFAULT_EXPORT,
                    drive_subject=drive_subject,
                )
                is not None
            )
        if available:
            home["present"] = present.model_dump(mode="json")
            return home
        reason = "unavailable_target"
    LOGGER.warning(
        "native presentation omitted: attempt=%s reason=%s", attempt_id, reason
    )
    return home


async def _todo_result_home(
    connection: AsyncConnection,
    scope: str,
    attempt_id: UUID,
    response: Answered | Partial,
    named: tuple[UUID, ...],
    stopping: tuple[UUID, ...],
    *,
    drive_subject: str | None,
) -> dict[str, object] | None:
    target = response.todo_result
    if target is None or not named:
        return None
    request_id = UUID(target.request_id)
    todo_id = UUID(target.todo_id)
    ancestors = _request_ancestors(scope, attempt_id, stopping)
    matching = (
        select(func.count())
        .select_from(ancestors)
        .where(ancestors.c.id == request_id, ancestors.c.input_id.in_(named))
        .scalar_subquery()
    )
    origin = (
        (
            await connection.execute(
                select(
                    message.c.role, message.c.source, message.c.text, message.c.home
                ).where(
                    message.c.id == request_id,
                    matching == len(named),
                )
            )
        )
        .mappings()
        .one_or_none()
    )
    if origin is None:
        return None
    typed_ref = origin["role"] == "owner" and cast(
        dict[str, object], origin["home"] or {}
    ).get("ref") == {"kind": "todo", "id": target.todo_id}
    from_wake = False
    if origin["role"] == "host" and origin["source"] == "work_wake":
        try:
            from_wake = json.loads(origin["text"])["record"]["id"] == target.todo_id
        except (ValueError, KeyError, TypeError):
            pass
    if not (
        typed_ref or from_wake or await _created_work(connection, request_id, todo_id)
    ):
        return None

    related: dict[str, object] = {"draft_ref": None}
    if target.file_ref is not None and target.file_ref.subject == drive_subject:
        related["file_ref"] = target.file_ref.model_dump(mode="json")
    if target.draft_ref is not None:
        try:
            saved = await draft_for_request(
                connection, request_id, UUID(target.draft_ref)
            )
        except ActionPersistenceDefect:
            LOGGER.error(
                "saved draft receipt failed integrity checks: attempt=%s", attempt_id
            )
            related["draft_error"] = "integrity"
        else:
            if saved is not None:
                related["draft_ref"] = target.draft_ref
    label = next(
        (line.strip()[:120] for line in response.text.splitlines() if line.strip()), ""
    )
    return {
        "todo_id": target.todo_id,
        "request_id": target.request_id,
        "label": label,
        **related,
    }


async def _draft_result_home(
    connection: AsyncConnection,
    scope: str,
    attempt_id: UUID,
    named: tuple[UUID, ...],
    stopping: tuple[UUID, ...],
    *,
    send_request: str | None,
) -> dict[str, object] | None:
    if not named:
        return None
    ancestors = _request_ancestors(scope, attempt_id, stopping)
    approved = workspace_approval.c
    wake = message.alias("approval_wake")
    verified_wake = (
        select(approved.id)
        .select_from(workspace_approval)
        .join(wake, wake.c.source_message_id == approved.id.cast(String))
        .join(ancestors, ancestors.c.id == wake.c.id)
        .where(
            ancestors.c.input_id.in_(named),
            wake.c.role == "host",
            wake.c.source == "workspace_approval",
            wake.c.source_conversation_id == scope,
            wake.c.parent_request_id == action.c.origin_message_id,
            approved.scope == scope,
            approved.origin_id == action.c.origin_message_id,
            approved.invocation_id == native_invocation.c.id,
            approved.product == "gmail",
            approved.operation == "create_draft",
            approved.state == "finished",
            approved.result["status"].as_string() == "complete",
            approved.result["draft_receipt"]["verification"].as_string() == "verified",
        )
        .correlate(action, native_invocation)
        .exists()
    )
    rows = (
        await connection.execute(
            select(
                action.c.id,
                native_invocation.c.request_message_id,
            )
            .join(native_invocation, native_invocation.c.action_id == action.c.id)
            .join(message, message.c.id == native_invocation.c.request_message_id)
            .where(
                native_invocation.c.validation == "accepted",
                native_invocation.c.tool_id == "gmail.create_draft",
                action.c.origin_message_id == message.c.id,
                action.c.execution_contract["claim_id"].as_string()
                == native_invocation.c.attempt_id.cast(String),
                action.c.tool_name == "gmail.create_draft",
                (
                    (action.c.status == "succeeded")
                    & (native_invocation.c.attempt_id == attempt_id)
                )
                | (
                    (action.c.status == "failed")
                    & (
                        action.c.result["error"]["code"].as_string()
                        == "approval_pending"
                    )
                    & verified_wake
                ),
                action.c.execution_contract["implementation_revision"].as_string()
                == WORKSPACE_MAIL_IMPLEMENTATION,
                native_invocation.c.ordinal
                == action.c.execution_contract["model_step_ordinal"].as_integer(),
                select(ancestors.c.id)
                .where(ancestors.c.id == message.c.id, ancestors.c.input_id.in_(named))
                .exists(),
            )
            .order_by(action.c.created_at, action.c.id)
        )
    ).all()
    drafts: list[dict[str, str]] = []
    review_action = None
    for row in rows:
        try:
            evidence = await read_verified_compose(connection, row.id)
        except ActionPersistenceDefect:
            LOGGER.error("draft presentation lacks exact evidence: action=%s", row.id)
            continue
        if not isinstance(evidence, VerifiedWorkspaceDraft):
            continue
        if send_request == str(row.id) and evidence.compose.editor is not None:
            review_action = send_request
        drafts.append(
            {
                "request_id": str(row.request_message_id),
                "create_action_id": str(row.id),
                "subject": evidence.compose.content.subject,
            }
        )
    if not drafts:
        return None
    result: dict[str, object] = {"drafts": drafts}
    if review_action is not None:
        result["send_request"] = review_action
    return result


async def publish_progress(
    owner: JarvisOwner,
    attempt_id: str,
    progress: AgentMessage,
    workspace: WorkspaceHost | None,
) -> None:
    identifier = uuid5(UUID(attempt_id), progress.message_id)
    async with owner.database.begin() as connection:
        row = await lock_native_attempt(connection, owner, attempt_id, live=False)
        if (
            row["fenced_at"] is not None
            or row["terminal_at"] is not None
            or row["settled"]
            or row["owner_epoch"] != str(owner.token)
        ):
            return
        if progress.phase != "commentary":
            raise NativeDefect("public progress requires native commentary")
        try:
            value = JarvisNativeMessage.model_validate_json(progress.text)
        except ValidationError as exc:
            raise NativeDefect("public progress violates its message contract") from exc
        if not isinstance(value.response, Progress):
            raise NativeDefect("native commentary requires a progress response")
        values = {
            "id": identifier,
            "role": "assistant",
            "text": value.response.text,
            "source": "native_progress",
            "memory_admitted": memory_is_admitted(connection),
            "source_conversation_id": row["conversation_id"],
            "source_message_id": None,
            "processed_at": datetime.now(UTC),
            "trace": {
                "native_attempt_id": attempt_id,
                "native_item_id": progress.message_id,
                "native_message_sha256": sha256(
                    progress.text.encode("utf-8")
                ).hexdigest(),
            },
        }
        existing = (
            (
                await connection.execute(
                    select(message).where(message.c.id == identifier)
                )
            )
            .mappings()
            .one_or_none()
        )
        if existing is None:
            grant = workspace.enrollment() if workspace else None
            home = await _delivery_home(
                connection,
                owner.scope_id,
                row["id"],
                value.response.present,
                value.response.artifact_links,
                drive_subject=grant.subject if grant else None,
            )
            await connection.execute(insert(message).values(**values, home=home))
        elif (
            existing["text"] != value.response.text
            or existing["trace"] != values["trace"]
        ):
            raise NativeDefect("public progress identity changed")


async def publish_product(
    connection: AsyncConnection,
    owner: JarvisOwner,
    attempt_id: str,
    inputs: dict[UUID, RowMapping],
    final: JarvisTerminal,
    rendered: RenderedTerminal,
    *,
    workspace: WorkspaceHost | None,
    interactive: bool = False,
) -> tuple[list[dict[str, object]], str | None]:
    """Publish carrier-independent Jarvis results in the caller's transaction."""
    statuses = {UUID(item.input_id): item for item in final.input_outcomes}
    if not set(statuses).issubset(inputs):
        raise NativeContentDefect(
            "final dispositions name input without live delivered authority"
        )
    # The native final consumes its delivered event. Only an explicit
    # continuation can ask the scheduler to open it again.
    for identifier in inputs.keys() - statuses.keys():
        statuses[identifier] = InputDisposition(
            input_id=str(identifier), disposition="complete"
        )
    timestamp = datetime.now(UTC)
    conclusion_id = uuid4() if rendered.content is not None else None
    response_id = str(conclusion_id) if conclusion_id is not None else None
    stopping = tuple(
        key for key, item in statuses.items() if item.disposition == "stop"
    )
    enrollment = None if workspace is None else workspace.enrollment()
    drive_subject = None if enrollment is None else enrollment.subject
    home: dict[str, object] = {}
    if rendered.content is not None and not isinstance(final.response, Silent):
        sources = await bind_sources(
            connection,
            owner.scope_id,
            UUID(attempt_id),
            set(statuses),
            set(stopping),
            final.sources,
            enrollment,
            nexus_account=owner.nexus_account_id,
        )
        present = final.response.present
        source_bound = False
        if present is not None and isinstance(present.ref, SourceRef):
            index = present.ref.slot - 1
            source_bound = (
                index < len(sources)
                and sources[index]["state"] == "available"
                and final.sources[index].request_id == present.request_id
            )
        home = await _delivery_home(
            connection,
            owner.scope_id,
            UUID(attempt_id),
            present,
            final.response.artifact_links,
            stopping,
            drive_subject=drive_subject,
            source_bound=source_bound,
        )
        home["sources_v1"] = sources
    if isinstance(final.response, Answered | Partial):
        link = await _todo_result_home(
            connection,
            owner.scope_id,
            UUID(attempt_id),
            final.response,
            tuple(statuses),
            stopping,
            drive_subject=drive_subject,
        )
        if link is not None:
            home["todo_result"] = link
    if rendered.content is not None:
        send_request = (
            final.response.send_request
            if isinstance(final.response, Answered | Partial)
            else None
        )
        drafts = await _draft_result_home(
            connection,
            owner.scope_id,
            UUID(attempt_id),
            tuple(statuses),
            stopping,
            send_request=send_request,
        )
        if send_request is not None and (
            drafts is None or "send_request" not in drafts
        ):
            LOGGER.warning(
                "native send review omitted: attempt=%s action=%s",
                UUID(attempt_id),
                send_request,
            )
        if drafts is not None:
            home.update(drafts)
    if stopping:
        await cancel_unentered_actions(connection, stopping, timestamp)
    settled_outcomes: list[dict[str, object]] = []
    updates: list[dict[str, object]] = []
    for identifier, disposition in statuses.items():
        target = inputs[identifier]
        state = {
            "complete": "completed",
            "continue": "pending",
            "waiting": "waiting",
            "stop": "stopped",
        }[disposition.disposition]
        wait_reason = (
            None
            if isinstance(disposition, InputDisposition)
            else disposition.wait_reason
        )
        if interactive and state == "pending":
            state = "waiting"
            wait_reason = "owner_input"
        refs: set[UUID] = set()
        approval_refs: list[str] = []
        continued_by: UUID | None = None
        if isinstance(disposition, ExternalReconciliationWait):
            refs = set(map(UUID, disposition.action_refs))
            component = await causal_component_ids(connection, (identifier,))
            actions = (
                (
                    await connection.execute(
                        select(action)
                        .where(action.c.origin_message_id.in_(component))
                        .order_by(action.c.id)
                        .with_for_update()
                    )
                )
                .mappings()
                .all()
            )
            by_id = {item["id"]: item for item in actions}
            if not refs.issubset(by_id):
                raise NativeContentDefect("waiting disposition named a foreign action")
            # A delayed outcome may already have been published while main
            # was finishing. Its own event carries this causal continuation.
            observed = await connection.scalar(
                select(message.c.id)
                .where(
                    message.c.source_conversation_id == owner.scope_id,
                    message.c.source == "action",
                    message.c.trace["action_id"].as_string().in_(tuple(map(str, refs))),
                )
                .order_by(message.c.created_at, message.c.id)
                .limit(1)
            )
            if observed is not None or all(
                by_id[ref]["status"] in {"succeeded", "failed", "cancelled"}
                for ref in refs
            ):
                state = "completed"
        elif isinstance(disposition, WorkspaceApprovalWait):
            approval_wait = await resolve_workspace_approval_wait(
                connection,
                owner.scope_id,
                identifier,
                set(map(UUID, disposition.approval_refs)),
            )
            if approval_wait is None:
                raise NativeContentDefect(
                    "waiting disposition named an invalid approval"
                )
            approval_refs, continued_by = approval_wait
            if continued_by is not None:
                state = "completed"
        elif (
            isinstance(disposition, InputWait)
            and wait_reason == "owner_input"
            and not final.has_question
            and await has_deferred_workspace_approval(
                connection, owner.scope_id, identifier, UUID(attempt_id)
            )
        ):
            raise NativeContentDefect("deferred approval needs an approval reference")
        trace = {**target["trace"], "native_attempt_id": attempt_id}
        trace.pop("native_context_retry", None)
        trace.pop("native_retry", None)
        trace.pop("waiting_action_ids", None)
        trace.pop("waiting_approval_refs", None)
        if state == "waiting" and refs:
            trace["waiting_action_ids"] = sorted(map(str, refs))
        if approval_refs:
            trace["waiting_approval_refs"] = approval_refs
        if continued_by is not None:
            trace["continued_by"] = str(continued_by)
        if state in {"completed", "stopped"}:
            trace["settlement"] = {
                "run_id": attempt_id,
                "through_checkpoint": str(identifier),
                "conclusion_message_id": response_id,
                "conclusion_kind": rendered.conclusion_kind,
                "outcome": rendered.outcome,
            }
        if len(canonical_json_bytes(trace)) > MAX_TRACE_BYTES:
            raise NativeContentDefect("request settlement trace exceeds its bound")
        updates.append(
            {
                "input_id": identifier,
                "request_state": state,
                "native_retry_after": None,
                "wait_reason": wait_reason if state == "waiting" else None,
                "processed_at": timestamp
                if state in {"completed", "stopped"}
                else None,
                "trace": trace,
            }
        )
        settled_outcomes.append(
            {
                "input_id": str(identifier),
                "disposition": {
                    "completed": "complete",
                    "stopped": "stop",
                    "pending": "continue",
                    "waiting": "waiting",
                }[state],
                "wait_reason": wait_reason if state == "waiting" else None,
                "action_refs": sorted(map(str, refs)) if state == "waiting" else [],
                **({"approval_refs": approval_refs} if approval_refs else {}),
            }
        )
    if updates:
        await connection.execute(
            update(message).where(message.c.id == bindparam("input_id")), updates
        )
    if conclusion_id is not None:
        await connection.execute(
            insert(message).values(
                id=conclusion_id,
                role="assistant",
                text=rendered.content,
                source="native_final",
                home=home,
                memory_admitted=memory_is_admitted(connection),
                source_conversation_id=owner.scope_id,
                processed_at=timestamp,
                trace={"native_attempt_id": attempt_id},
            )
        )
        await enqueue_notice(
            connection,
            conclusion_id,
            kind="question"
            if rendered.outcome == "needs_input"
            or (final.has_question and final.waits_for_owner)
            or "send_request" in home
            else "reply",
        )
    return settled_outcomes, response_id
