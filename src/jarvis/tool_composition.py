"""Production tool-catalog composition."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import partial
from uuid import UUID

import httpx
from llm_tools import (
    BraveSearchProvider,
    SafeWebReader,
    ToolCatalog,
    Unavailable,
    WebSearchInput,
    WebSearchPolicy,
    bind_brave_web_search,
    bind_web_read,
    web_family,
    web_search_source_operation,
)
from llm_tools.schema import JsonObject

from jarvis.actions import ActionStore
from jarvis.admission import JarvisOwner
from jarvis.agent_control import AgentController
from jarvis.agent_tools import agent_family
from jarvis.attachment_tools import submission_family
from jarvis.attachments import AttachmentStore
from jarvis.connectors import GoogleTokenManager, MapsReadConnector
from jarvis.event_polling import EventPoller
from jarvis.event_tools import events_family
from jarvis.events import EventStore
from jarvis.gmail_arrivals import GmailArrivalSource
from jarvis.library_tools import library_family
from jarvis.mail_files import MailFiles
from jarvis.memory_service import MemoryService
from jarvis.memory_tools import memory_family
from jarvis.nexus_library import LibraryStore
from jarvis.read_tools import maps_family
from jarvis.receipt_tools import receipt_family
from jarvis.settings import Settings
from jarvis.work import WorkStore
from jarvis.work_tools import work_family
from jarvis.workspace_catalog import catalog_reads
from jarvis.workspace_consent import WorkspaceApprovals
from jarvis.workspace_mcp import (
    GMAIL_ATTACHMENT_READ_SCOPE,
    WorkspaceApprovalCall,
    WorkspaceError,
    WorkspaceMcpClient,
)
from jarvis.workspace_permissions import agent_read_only
from jarvis.workspace_quota import GmailQuota
from jarvis.workspace_reads import (
    WorkspaceReadAccess,
    WorkspaceReads,
    workspace_read_families,
)
from jarvis.workspace_write_models import DraftEditorStamp
from jarvis.workspace_writes import WorkspaceWrites
from jarvis.write_tools import (
    CATALOG_WRITE_SPEC,
    GMAIL_CREATE_DRAFT_SPEC,
    workspace_write_family,
)


@dataclass(frozen=True, slots=True)
class ToolComposition:
    catalog: ToolCatalog
    library: LibraryStore
    workspace_approvals: WorkspaceApprovals
    dispatch_workspace_approval: Callable[[], Awaitable[bool]]
    workspace_writes: WorkspaceWrites
    event_poller: EventPoller
    attachments: AttachmentStore
    mail_files: MailFiles
    google_read: WorkspaceReads
    web_source_operation: Callable[[WebSearchInput], JsonObject | None]


def build_tool_composition(
    *,
    owner: JarvisOwner,
    settings: Settings,
    tokens: GoogleTokenManager,
    google_api_http: httpx.AsyncClient,
    nexus_http: httpx.AsyncClient,
    workspace_access: Callable[[], WorkspaceReadAccess],
    maps_http: httpx.AsyncClient,
    brave_http: httpx.AsyncClient,
    memory: MemoryService,
    actions: ActionStore,
    agents: AgentController,
    work: WorkStore,
    events: EventStore,
    editor_stamp: DraftEditorStamp | None = None,
) -> ToolComposition:
    enrollment = tokens.enrollment()
    quota = (
        GmailQuota(owner.database, enrollment.project_id)
        if enrollment is not None
        else None
    )

    async def debit(grant_id: UUID, tool: str) -> None:
        current = tokens.enrollment()
        if quota is None or current is None or current.grant_id != grant_id:
            raise WorkspaceError("grant_unavailable")
        await quota.debit(tool)

    attachments = AttachmentStore(
        owner.database,
        settings.owner_scope,
        spool_directory=settings.runtime_state_directory / "uploads",
        scratch_directory=settings.file_scratch_directory,
    )

    def current_grant() -> UUID | None:
        current = tokens.enrollment()
        return None if current is None else current.grant_id

    workspace_approvals = WorkspaceApprovals(
        owner.database, owner.scope_id, current_grant
    )
    workspace = WorkspaceMcpClient(
        google_api_http,
        credential=tokens.credential,
        debit=debit,
        approvals=workspace_approvals,
        transfer_scratch=attachments.transfer_scratch,
    )
    tokens.on_grant_loss = workspace.invalidate
    tokens.on_drive_loss = workspace.invalidate_drive

    def has_attachment_scope() -> bool:
        current = tokens.enrollment()
        return (
            current is not None
            and enrollment is not None
            and current.grant_id == enrollment.grant_id
            and GMAIL_ATTACHMENT_READ_SCOPE in current.scopes
        )

    google_read = WorkspaceReads(
        workspace,
        account=None if enrollment is None else enrollment.account,
        grant_id=None if enrollment is None else enrollment.grant_id,
        access=workspace_access,
        subject=None if enrollment is None else enrollment.subject,
        attachments=attachments,
        has_attachment_scope=has_attachment_scope,
    )
    mail_files = MailFiles(
        google_read,
        settings.host_secrets,
        stage_root=settings.runtime_state_directory.parent / "mail-stage",
    )

    def draft_stamp(grant_id: UUID) -> DraftEditorStamp | None:
        current = tokens.enrollment()
        if (
            current is not None
            and editor_stamp is not None
            and current.grant_id == grant_id
            and current.subject == editor_stamp.google_sub
        ):
            return editor_stamp
        return None

    workspace_writes = WorkspaceWrites(
        workspace,
        mail_files,
        editor_stamp=draft_stamp,
    )

    async def require_approval_grant(call: WorkspaceApprovalCall) -> None:
        current = tokens.enrollment()
        if current is None or (current.grant_id, current.account) != (
            call.request.grant_id,
            call.account,
        ):
            raise WorkspaceError("grant_unavailable", known_no_effect=True)

    async def recheck_approval(
        call: WorkspaceApprovalCall, origin: UUID | None
    ) -> None:
        await require_approval_grant(call)
        if agent_read_only(call.request.product, call.request.operation) is False:
            action = await actions.action_for_invocation(call.invocation)
            if (
                action is None
                or origin != action.origin_message_id
                or action.workspace_effect is None
            ):
                raise WorkspaceError("invocation_unavailable", known_no_effect=True)
            await workspace_writes.recheck_approval(
                action.workspace_effect, call, partial(require_approval_grant, call)
            )

    async def observe_draft(
        call: WorkspaceApprovalCall, response: dict[str, object]
    ) -> dict[str, object]:
        action = await actions.action_for_invocation(call.invocation)
        if action is None or action.workspace_effect is None:
            return {}
        return await workspace_writes.approval_draft_receipt(
            action.workspace_effect,
            call,
            response,
            partial(require_approval_grant, call),
        )

    gmail_reads, calendar_reads, drive_reads = workspace_read_families(google_read)
    native_reads = catalog_reads(workspace, google_read.grant_id, workspace_access)
    maps = MapsReadConnector(
        client=maps_http,
        api_key=settings.maps_api_key.get_secret_value(),
    )
    search_policy = WebSearchPolicy()
    brave = BraveSearchProvider(
        brave_http,
        api_key=settings.brave_api_key.get_secret_value(),
        policy=search_policy,
    )
    library = LibraryStore(
        owner.database,
        owner.scope_id,
        nexus_http,
        settings.nexus_origin,
        settings.nexus_library_token.get_secret_value(),
        str(settings.nexus_library_account_id),
        tier=settings.nexus_library_tier,
        storage=settings.nexus_storage_origin,
        attachments=attachments,
        google_read=google_read,
        current_google_grant=current_grant,
    )
    catalog = ToolCatalog.compose(
        (
            agent_family(agents),
            workspace_write_family(
                gmail_reads, GMAIL_CREATE_DRAFT_SPEC, workspace_writes
            ),
            workspace_write_family(native_reads, CATALOG_WRITE_SPEC, workspace_writes),
            calendar_reads,
            drive_reads,
            maps_family(maps),
            web_family(
                search=bind_brave_web_search(
                    brave,
                    policy=search_policy,
                    operation_deadline_seconds=12.0,
                ),
                read=bind_web_read(SafeWebReader()),
            ),
            library_family(library),
            memory_family(memory),
            receipt_family(owner),
            work_family(work),
            events_family(events),
            submission_family(attachments),
        )
    )
    if any(
        isinstance(catalog.binding(tool_id).execute, Unavailable)
        for tool_id in catalog.tool_ids
    ):
        raise RuntimeError("every application binding must be available")
    event_poller = EventPoller(
        store=events,
        source=(
            GmailArrivalSource(
                workspace,
                enrollment.account,
                enrollment.grant_id,
                enrollment.pending_label_id,
            )
            if enrollment is not None and enrollment.pending_label_id is not None
            else None
        ),
    )
    events.notify_changed = event_poller.notify_changed
    return ToolComposition(
        catalog,
        library,
        workspace_approvals,
        partial(
            workspace_approvals.run_one, workspace, recheck_approval, observe_draft
        ),
        workspace_writes,
        event_poller,
        attachments,
        mail_files,
        google_read,
        partial(web_search_source_operation, policy=search_policy),
    )


def google_tokens(settings: Settings, http: httpx.AsyncClient) -> GoogleTokenManager:
    return GoogleTokenManager(
        state_path=settings.google_oauth_state_path,
        client=http,
        client_id=settings.google_oauth_client_id.get_secret_value(),
        client_secret=settings.google_oauth_client_secret.get_secret_value(),
        active_key_version=settings.connector_encryption_key_version,
        single_secret=settings.connector_encryption_secret.get_secret_value(),
        project_id=settings.workspace_project_id,
    )


__all__ = [
    "ToolComposition",
    "build_tool_composition",
    "google_tokens",
]
