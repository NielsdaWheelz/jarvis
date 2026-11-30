"""Noncredential workspace grant identity for admission of overlapping writes."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.actions import stored_action
from jarvis.citation_sources import read_original_source
from jarvis.db import action, message, workspace_action_grant, workspace_grant_subject
from jarvis.ownership import Database
from jarvis.workspace_enrollment import WorkspaceEnrollment
from jarvis.workspace_mcp import WorkspaceError
from jarvis.workspace_write_models import FrozenCompose, FrozenWorkspaceWrite

_OPEN = ("queued", "executing", "uncertain")


async def _identify(
    connection: AsyncConnection,
    grant_id: UUID,
    current: WorkspaceEnrollment | None,
    *,
    scope: str | None = None,
    declared: str | None = None,
) -> dict[str, object]:
    existing = (
        await connection.execute(
            select(workspace_grant_subject).where(
                workspace_grant_subject.c.grant_id == grant_id
            )
        )
    ).one_or_none()
    if current is not None and current.grant_id != grant_id:
        current = None
    if scope is None and existing is not None:
        assert current is not None
        if existing.subject != current.subject:
            raise WorkspaceError("workspace_grant_identity_conflict")
        return {}
    query = (
        select(action, message.c.source_conversation_id)
        .join_from(action, message, message.c.id == action.c.origin_message_id)
        .where(workspace_action_grant == grant_id)
    )
    if scope is not None:
        scoped = query.with_only_columns(action.c.id).where(
            message.c.source_conversation_id == scope
        )
        if existing is None:
            scoped = scoped.where(action.c.status.in_(_OPEN))
        query = query.where(scoped.correlate(None).exists())
    rows = await connection.stream(query)
    originals: dict[str, WorkspaceEnrollment | FrozenWorkspaceWrite] = {}
    witnesses: set[str] = set()
    count = 0
    scoped_action = False
    if current is not None:
        originals[current.account] = current
        witnesses.add(current.subject)
    if existing is not None:
        witnesses.add(existing.subject)
    async for row in rows.mappings():
        stored = stored_action(row)
        frozen = stored.workspace_effect
        if frozen is None:
            continue
        if (
            frozen.action_id != stored.id
            or frozen.grant_id != grant_id
            or frozen.tool != stored.tool_name
        ):
            raise WorkspaceError("workspace_grant_evidence_invalid")
        if scope == row["source_conversation_id"]:
            scoped_action = True
            count += stored.status in _OPEN
        originals[frozen.account] = frozen
        if (
            frozen.tool == "gmail.create_draft"
            and isinstance(frozen.effect, FrozenCompose)
            and row["execution_contract"]["workspace"]["grant_id"] == str(grant_id)
            and row["execution_contract"]["workspace"]["action_id"] == str(stored.id)
            and frozen.effect.editor is not None
        ):
            witnesses.add(frozen.effect.editor.google_sub)
    if scope is not None and not (count or (scoped_action and existing is not None)):
        raise WorkspaceError("unresolved_workspace_grant_not_found")

    # Only the original writer's available slot, reverified against its named reads,
    # may attest a subject. Operator input never goes to the source reader.
    marker = {"state": "available", "grant_id": str(grant_id)}
    sources = await connection.execute(
        select(message.c.source_conversation_id, message.c.home["sources_v1"]).where(
            message.c.role == "assistant",
            message.c.source == "native_final",
            message.c.home.contains({"sources_v1": [marker]}),
        )
    )
    for source_scope, slots in sources:
        for item in slots:
            if not isinstance(item, dict):
                continue
            slot = cast(dict[str, Any], item)
            subject = slot.get("subject")
            if (
                any(slot.get(k) != v for k, v in marker.items())
                or not isinstance(subject, str)
                or not 1 <= len(subject.encode()) <= 255
            ):
                continue
            for original in originals.values():
                detail = await read_original_source(
                    connection, source_scope, slot, original
                )
                if detail["state"] == "available":
                    witnesses.add(subject)
                    break
    if len(witnesses) > 1 or (
        witnesses and declared is not None and declared not in witnesses
    ):
        raise WorkspaceError("workspace_grant_identity_conflict")
    subject = next(iter(witnesses), declared)
    provenance = existing.provenance if existing is not None else None
    if existing is None and subject is not None:
        provenance = (
            "enrollment" if current else "original" if witnesses else "operator"
        )
        await connection.execute(
            workspace_grant_subject.insert().values(
                grant_id=grant_id, subject=subject, provenance=provenance
            )
        )
    return {
        "grant_id": str(grant_id),
        "actions": count,
        "subject": subject,
        "provenance": provenance,
    }


async def observe_workspace_grant(
    database: Database, grant: WorkspaceEnrollment | None
) -> None:
    """Retain signed enrollment before any collector can invalidate its generation."""
    if grant is not None:
        async with database.begin() as connection:
            await _identify(connection, grant.grant_id, grant)


async def identify_workspace_grant(
    database: Database,
    scope: str,
    grant_id: UUID | None,
    declared: str | None,
    current: WorkspaceEnrollment | None,
) -> dict[str, object]:
    if declared is not None and (
        grant_id is None
        or not 1 <= len(declared.encode()) <= 255
        or not declared.isprintable()
        or declared.strip() != declared
    ):
        raise WorkspaceError("invalid_workspace_grant_declaration")
    async with database.begin() as connection:
        if grant_id is not None:
            return await _identify(
                connection, grant_id, current, scope=scope, declared=declared
            )
        rows = await connection.execute(
            select(workspace_action_grant, func.count())
            .join_from(action, message, message.c.id == action.c.origin_message_id)
            .outerjoin(
                workspace_grant_subject,
                workspace_grant_subject.c.grant_id == workspace_action_grant,
            )
            .where(
                workspace_grant_subject.c.grant_id.is_(None),
                message.c.source_conversation_id == scope,
                action.c.status.in_(_OPEN),
                workspace_action_grant.is_not(None),
            )
            .group_by(workspace_action_grant)
            .order_by(workspace_action_grant)
        )
        return {"unidentified_grants": {str(g): n for g, n in rows}}
