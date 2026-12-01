"""Execute one immutable Workspace action under its live host authority."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Literal
from uuid import UUID

from llm_tools import DeclaredToolFailure, ExecutionContext, HandlerSuccess
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.action_requests import CanonicalUuid
from jarvis.mail_files import MailFileFailure
from jarvis.workspace_catalog import CATALOG_RPC_LIMIT, CATALOG_WRITE_ID
from jarvis.workspace_mcp import (
    WorkspaceError,
    workspace_attempts,
)
from jarvis.workspace_write_models import (
    CalendarWriteReceipt,
    CatalogWriteReceipt,
    DraftWriteReceipt,
    DriveWriteReceipt,
    FrozenDriveCreate,
    FrozenDriveRevise,
    FrozenWorkspaceWrite,
)

if TYPE_CHECKING:
    from jarvis.workspace_writes import WorkspaceWrites

type WorkspaceReceipt = (
    DraftWriteReceipt | CalendarWriteReceipt | DriveWriteReceipt | CatalogWriteReceipt
)


def submission_source_id(frozen: FrozenWorkspaceWrite) -> UUID | None:
    effect = frozen.effect
    return (
        effect.source.submission_id
        if isinstance(effect, FrozenDriveCreate | FrozenDriveRevise)
        else None
    )


def write_rpc_limit(tool: str) -> int:
    # Discovery and supporting RPCs share a budget under one write entry.
    from jarvis.write_tools import GMAIL_WRITE_POLICY

    return (
        CATALOG_RPC_LIMIT
        if tool == CATALOG_WRITE_ID
        else GMAIL_WRITE_POLICY.max_attempts
    )


class WorkspaceWriteFailure(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    type: Literal["WorkspaceWriteFailure"] = "WorkspaceWriteFailure"
    code: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,95}$")]
    retry_at: AwareDatetime | None = None
    known_no_effect: bool = False
    differences: Annotated[str, Field(max_length=8192)] | None = None


class GoogleWriteFailure(WorkspaceWriteFailure):
    """The current result adds safe provider facts to the historical write contract."""

    origin: str | None = None
    representation: str | None = None
    service: str | None = None
    operation: str | None = None
    http_status: int | None = None
    rpc_code: int | None = None
    provider_reason: str | None = None
    approval_ref: CanonicalUuid | None = Field(
        default=None, exclude_if=lambda ref: ref is None
    )


def workspace_failure(
    exc: WorkspaceError, *, service: str | None = None, operation: str | None = None
) -> GoogleWriteFailure:
    from jarvis.workspace_writes import WorkspaceWriteConflict

    detail = None
    if isinstance(exc, WorkspaceWriteConflict):
        detail = json.dumps(exc.differences, ensure_ascii=False, separators=(",", ":"))
        if len(detail.encode()) > 8192:
            detail = json.dumps({"changed_fields": sorted(exc.differences)})
    return GoogleWriteFailure(
        origin=exc.origin,
        representation=exc.representation,
        service=exc.request.product if exc.request else service,
        operation=exc.request.operation if exc.request else operation,
        http_status=exc.http_status,
        rpc_code=exc.rpc_code,
        provider_reason=exc.provider_reason,
        approval_ref=str(exc.approval_ref) if exc.approval_ref is not None else None,
        code=exc.kind,
        retry_at=exc.retry_at,
        differences=detail,
        known_no_effect=exc.known_no_effect,
    )


@dataclass(frozen=True, slots=True)
class WorkspaceWriteEntry:
    frozen: FrozenWorkspaceWrite
    invocation_id: UUID
    authorize: Callable[[AsyncConnection | None], Awaitable[None]]
    prepare_attempts: int
    prepare_seconds: float

    async def before_send(self) -> None:
        await self.authorize(None)


async def execute_workspace_write(
    writes: WorkspaceWrites,
    context: ExecutionContext,
) -> HandlerSuccess[WorkspaceReceipt]:
    from jarvis.actions import ActionPositionRecorder

    recorder = context.recorder
    if not isinstance(recorder, ActionPositionRecorder):
        raise RuntimeError("workspace write requires its durable action recorder")
    entry = recorder.workspace_entry
    if (
        entry is None
        or str(entry.frozen.action_id) != context.effect_id
        or context.position != context.effect_id
        or entry.frozen.tool != context.grant.id
    ):
        raise RuntimeError("workspace write differs from its recorded action")
    try:
        seconds = context.grant.limits.deadline_seconds - entry.prepare_seconds
        maximum = write_rpc_limit(entry.frozen.tool) - entry.prepare_attempts
        if seconds <= 0 or maximum <= 0:
            raise WorkspaceError("budget_exceeded", known_no_effect=True)
        with workspace_attempts(maximum, seconds=seconds):
            result = await writes.execute(
                entry.frozen,
                invocation_id=str(entry.invocation_id),
                before_send=entry.before_send,
                record_ack=recorder.record_workspace_ack,
                capture_draft=recorder.capture_draft_revision
                if entry.frozen.tool == "gmail.create_draft"
                else None,
            )
    except MailFileFailure as exc:
        raise DeclaredToolFailure(exc.detail, actual_attempts=1) from exc
    except WorkspaceError as exc:
        raise DeclaredToolFailure(workspace_failure(exc), actual_attempts=1) from exc
    return HandlerSuccess(
        result.for_callback() if isinstance(result, CatalogWriteReceipt) else result,
        actual_attempts=1,
    )
