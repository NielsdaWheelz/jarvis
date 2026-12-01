"""Freeze an enrolled Workspace action and record the provider acknowledgement."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email import policy
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
from email.parser import BytesParser
from uuid import UUID

from jarvis._secrets import contains_secret
from jarvis._thread_io import finish_entered
from jarvis.gmail_drafts import (
    WorkspaceReplyParent,
    provider_id,
    provider_labels,
    reply_subject_matches,
    workspace_draft_content,
    workspace_draft_snapshot,
    workspace_raw,
    workspace_reply_parent,
)
from jarvis.mail_files import MailFileFailure, MailFiles
from jarvis.workspace_catalog import (
    CATALOG_WRITE_ID,
    WIRE_BYTES,
    require_native_route,
)
from jarvis.workspace_links import workspace_link
from jarvis.workspace_mcp import (
    Fence,
    WorkspaceApprovalCall,
    WorkspaceError,
    WorkspaceMcpClient,
    workspace_attempts,
)
from jarvis.workspace_permissions import require_owner_calendar
from jarvis.workspace_write_models import (
    CatalogWriteReceipt,
    CreateDraft,
    DraftEditorStamp,
    DraftObservation,
    DraftSnapshot,
    DraftWriteReceipt,
    FrozenCatalogWrite,
    FrozenCompose,
    FrozenDiscard,
    FrozenWorkspaceWrite,
    GmailContent,
    Mailbox,
)
from jarvis.write_tools import GMAIL_WRITE_POLICY, WRITE_TOOL_IDS

type Obj = dict[str, object]
type Receipt = DraftWriteReceipt | CatalogWriteReceipt
type AckRecorder = Callable[[Receipt], Awaitable[None]]

_PARSE_ERRORS = (ValueError, LookupError, HeaderParseError, RecursionError)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class WorkspaceWriteConflict(WorkspaceError):
    """Only the bounded host-observed differences are safe to surface in chat."""

    def __init__(self, kind: str, differences: Obj):
        super().__init__(kind)
        self.differences: Obj = {
            key: {"changed": True} if contains_secret(value, ()) else value
            for key, value in differences.items()
        }


@dataclass(slots=True)
class _DraftExchange:
    client: WorkspaceMcpClient
    grant: UUID
    account: str
    invocation: str
    fence: Fence
    offer_approval: bool = True

    async def call(
        self,
        tool: str,
        args: Obj,
        *,
        raw: bool = False,
        preflight: Fence | None = None,
        write: bool = False,
    ) -> Obj:
        possible_effect = False

        async def before_send() -> None:
            nonlocal possible_effect
            possible_effect = False
            try:
                await self.fence()
                if preflight is not None:
                    await preflight()
                    await self.fence()
            except WorkspaceError:
                raise
            except (Exception, asyncio.CancelledError):
                raise WorkspaceError("preflight_unavailable") from None
            possible_effect = write

        try:
            result = await self.client.call(
                "gmail",
                tool,
                args,
                grant_id=self.grant,
                invocation_id=self.invocation,
                before_send=before_send,
                max_response_bytes=GMAIL_WRITE_POLICY.raw_bytes
                if raw
                else GMAIL_WRITE_POLICY.metadata_bytes,
                offer_approval=self.offer_approval,
            )
        except WorkspaceError as exc:
            if not write and exc.kind == "uncertain":
                failure = WorkspaceError("read_unavailable")
                failure.request = exc.request
                raise failure from None
            if write and not possible_effect:
                exc.known_no_effect = True
            if write and not possible_effect and exc.kind == "uncertain":
                failure = WorkspaceError("preflight_unavailable", known_no_effect=True)
                failure.request = exc.request
                raise failure from None
            raise
        except (asyncio.CancelledError, TimeoutError, OSError):
            if possible_effect:
                raise WorkspaceError("uncertain") from None
            raise
        if not write:
            await self.fence()
        return result


async def _record_ack[R: Receipt](receipt: R, recorder: AckRecorder | None) -> R:
    if recorder is None:
        return receipt

    async def persist() -> None:
        await recorder(receipt)

    # Join the entered receipt transaction even if the executor is cancelled.
    commit = asyncio.create_task(persist())
    try:
        try:
            await asyncio.shield(commit)
        except asyncio.CancelledError:
            await finish_entered(commit)
            if isinstance(receipt, CatalogWriteReceipt):
                return receipt
            return receipt.with_readback("readback_unavailable")
    except (Exception, asyncio.CancelledError):
        # Final local settlement can still take custody of this ack.
        return receipt.with_readback("ack_recording_failed")
    return receipt


@dataclass(frozen=True, slots=True)
class _Draft:
    observation: DraftObservation
    message: EmailMessage


async def _draft(io: _DraftExchange, draft_id: str) -> _Draft:
    payload = await io.call(
        "get_draft", {"draftId": draft_id, "messageFormat": "RAW"}, raw=True
    )

    def decode() -> _Draft:
        labels = provider_labels(payload)
        if provider_id(payload, "id") != draft_id:
            raise WorkspaceError("draft_identity_differs")
        if "DRAFT" not in labels or labels.intersection({"SENT", "TRASH"}):
            raise WorkspaceWriteConflict(
                "draft_not_active",
                {
                    "draft_id": draft_id,
                    "observed_message_id": provider_id(payload, "messageId"),
                    "observed_state_labels": sorted(
                        labels & {"DRAFT", "SENT", "TRASH"}
                    ),
                },
            )
        raw = workspace_raw(payload.get("raw"))
        message = BytesParser(policy=policy.default).parsebytes(raw)
        if not raw or message.defects or not message.keys():
            raise ValueError("invalid draft")
        subjects = message.get_all("Subject", [])
        if len(subjects) > 1 or (subjects and subjects[0].defects):
            raise ValueError("ambiguous draft subject")
        subject = str(subjects[0]) if subjects else None
        message_id = provider_id(payload, "messageId")
        return _Draft(
            DraftObservation(
                draft_id=draft_id,
                message_id=message_id,
                thread_id=provider_id(payload, "threadId"),
                digest=_digest(raw),
                subject=subject,
                link=workspace_link(
                    payload.get("viewUrl"), "gmail", message_id, account=io.account
                ),
                observed_at=datetime.now(UTC),
            ),
            message,
        )

    try:
        result = await asyncio.to_thread(decode)
    except _PARSE_ERRORS:
        raise WorkspaceError("draft_unreadable") from None
    await io.fence()
    return result


async def _parent(
    io: _DraftExchange, thread: str, message_id: str
) -> WorkspaceReplyParent:
    raw = await io.call(
        "get_message",
        {"messageId": message_id, "messageFormat": "RAW"},
        raw=True,
    )
    if provider_id(raw, "id") != message_id or provider_id(raw, "threadId") != thread:
        raise WorkspaceError("reply_parent_changed")
    return await asyncio.to_thread(
        workspace_reply_parent, workspace_raw(raw.get("raw"))
    )


def _plain_addresses(content: GmailContent) -> None:
    for mailbox in (*content.to, *content.cc, *content.bcc):
        # The public wire takes plain addr-spec strings and has no display-name field.
        try:
            address = Address(addr_spec=mailbox.address)
        except (ValueError, HeaderParseError):
            raise WorkspaceError("unrepresentable_recipient") from None
        if mailbox.name or not address.domain or address.addr_spec != mailbox.address:
            raise WorkspaceError("unrepresentable_recipient")


async def _compose(
    io: _DraftExchange,
    files: MailFiles,
    action_id: UUID,
    request: CreateDraft,
) -> FrozenCompose:
    parent = None
    content = request.content
    if (reply := content.reply_to) is not None:
        parent = await _parent(io, reply.thread_id, reply.parent_message_id)
        if parent.rfc_id != reply.parent_rfc822_message_id:
            raise WorkspaceError("reply_parent_changed")
    if parent is not None and not reply_subject_matches(
        content.subject, parent.subject
    ):
        raise WorkspaceError("reply_subject_changed")
    _plain_addresses(content)
    content = content.model_copy(update={"body_text": _lf(content.body_text)})
    staged = await files.stage(
        action_id, request.files, invocation_id=io.invocation, before_send=io.fence
    )
    return FrozenCompose(
        tool="gmail.create_draft",
        old=None,
        content=content,
        files=staged,
        references=parent.references if parent else (),
        quote_digest=_digest(parent.quote.encode())
        if parent and parent.quote is not None
        else None,
        expected_body_digest=None,
    )


def _lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _verify_content(
    expected: FrozenCompose, draft: _Draft, account: str
) -> tuple[bool, DraftSnapshot]:
    try:
        snapshot, _ = workspace_draft_content(draft.message, account)
    except _PARSE_ERRORS:
        raise WorkspaceError("unrepresentable_draft_mime") from None
    content = expected.content
    if (
        snapshot.model_dump(mode="json", include={"to", "cc", "bcc", "subject"})
        != content.model_dump(mode="json", include={"to", "cc", "bcc", "subject"})
        or snapshot.files != expected.files
        or snapshot.references != expected.references
        or snapshot.in_reply_to
        != (content.reply_to.parent_rfc822_message_id if content.reply_to else None)
        or (
            content.reply_to is not None
            and draft.observation.thread_id != content.reply_to.thread_id
        )
    ):
        raise WorkspaceError("draft_content_differs")
    if not expected.matches_observed_body(snapshot.body_text):
        raise WorkspaceError("draft_body_differs")
    observed = workspace_draft_snapshot(draft.message, snapshot)
    return snapshot.body_text != content.body_text, observed


class WorkspaceWrites:
    def __init__(
        self,
        client: WorkspaceMcpClient,
        mail_files: MailFiles,
        *,
        editor_stamp: Callable[[UUID], DraftEditorStamp | None] | None = None,
    ):
        self._client = client
        self._files = mail_files
        self._editor_stamp = editor_stamp

    async def recheck_approval(
        self, frozen: FrozenWorkspaceWrite, call: WorkspaceApprovalCall, fence: Fence
    ) -> None:
        effect = frozen.effect
        request = call.request
        if (frozen.grant_id, frozen.account) != (request.grant_id, call.account):
            raise WorkspaceError("grant_unavailable", known_no_effect=True)
        if isinstance(effect, FrozenCatalogWrite):
            if (effect.product, effect.name, require_native_route(effect)) == (
                request.product,
                request.operation,
                call.arguments,
            ):
                return
        elif isinstance(effect, FrozenCompose) and (
            request.product,
            request.operation,
        ) == ("gmail", "create_draft"):
            await self._check_reply_parent(
                _DraftExchange(
                    self._client,
                    frozen.grant_id,
                    frozen.account,
                    str(call.invocation),
                    fence,
                    offer_approval=False,
                ),
                effect,
            )
            return
        raise WorkspaceError("approval_target_changed", known_no_effect=True)

    async def prepare(
        self,
        tool: str,
        arguments: Mapping[str, object],
        *,
        action_id: UUID,
        grant_id: UUID,
        account: str,
        invocation_id: str,
        before_send: Fence,
    ) -> FrozenWorkspaceWrite:
        if tool not in WRITE_TOOL_IDS:
            raise WorkspaceError("unsupported")
        if tool == CATALOG_WRITE_ID:
            await before_send()
            call = FrozenCatalogWrite.model_validate(arguments)
            args = require_native_route(call)
            if (call.product, call.name) == ("calendar", "create_event"):
                require_owner_calendar(args.get("calendarId", "primary"), account)
            return FrozenWorkspaceWrite(
                action_id=action_id, grant_id=grant_id, account=account, effect=call
            )
        with workspace_attempts(
            GMAIL_WRITE_POLICY.max_attempts,
            seconds=GMAIL_WRITE_POLICY.operation_seconds,
        ):
            await before_send()
            try:
                account = Mailbox(name=None, address=account).address
                io = _DraftExchange(
                    self._client, grant_id, account, invocation_id, before_send
                )
                effect = await _compose(
                    io, self._files, action_id, CreateDraft.model_validate(arguments)
                )
                if self._editor_stamp is not None:
                    effect = effect.model_copy(
                        update={"editor": self._editor_stamp(grant_id)}
                    )
            except MailFileFailure:
                raise
            except (TypeError, *_PARSE_ERRORS):
                raise WorkspaceError("unrepresentable") from None
            try:
                await io.fence()
                return FrozenWorkspaceWrite(
                    action_id=action_id,
                    grant_id=grant_id,
                    account=account,
                    effect=effect,
                )
            except BaseException:
                if effect.files:
                    await self._files.discard(action_id)
                raise

    async def execute(
        self,
        frozen: FrozenWorkspaceWrite,
        *,
        invocation_id: str,
        before_send: Fence,
        record_ack: AckRecorder | None = None,
        capture_draft: Callable[[DraftSnapshot], None] | None = None,
    ) -> Receipt:
        effect = frozen.effect
        if isinstance(effect, FrozenDiscard) or frozen.tool not in WRITE_TOOL_IDS:
            raise WorkspaceError("unsupported", known_no_effect=True)
        if isinstance(effect, FrozenCatalogWrite):
            args = require_native_route(effect)
            result = await self._client.call_catalogued(
                effect.product,
                effect.name,
                args,
                grant_id=frozen.grant_id,
                invocation_id=invocation_id,
                before_send=before_send,
                write=True,
                max_response_bytes=WIRE_BYTES,
            )
            response = json.dumps(
                result,
                ensure_ascii=False,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
            now = datetime.now(UTC)
            return await _record_ack(
                CatalogWriteReceipt(
                    action_id=frozen.action_id,
                    grant_id=frozen.grant_id,
                    account=frozen.account,
                    acknowledged_at=now,
                    observed_at=now,
                    verification="unverified",
                    reason="acknowledgement_only",
                    product=effect.product,
                    operation=effect.name,
                    response_text=response.decode(),
                    response_bytes=len(response),
                    response_digest=_digest(response),
                ),
                record_ack,
            )
        with workspace_attempts(
            GMAIL_WRITE_POLICY.max_attempts,
            seconds=GMAIL_WRITE_POLICY.operation_seconds,
        ):
            io = _DraftExchange(
                self._client,
                frozen.grant_id,
                frozen.account,
                invocation_id,
                before_send,
            )
            try:
                await io.fence()
            except WorkspaceError as e:
                e.known_no_effect = True
                raise
            if not isinstance(effect, FrozenCompose):
                raise WorkspaceError("unsupported", known_no_effect=True)
            receipt = await self._create(io, frozen, effect)
            receipt = await _record_ack(receipt, record_ack)
            if receipt.reason != "readback_pending":
                return receipt
            return await self._readback(io, effect, receipt, capture_draft)

    async def approval_draft_receipt(
        self,
        frozen: FrozenWorkspaceWrite,
        call: WorkspaceApprovalCall,
        response: Obj,
        fence: Fence,
    ) -> Obj:
        effect = frozen.effect
        if not isinstance(effect, FrozenCompose) or (
            call.request.product,
            call.request.operation,
            call.request.grant_id,
            call.account,
        ) != ("gmail", "create_draft", frozen.grant_id, frozen.account):
            raise WorkspaceError("approval_target_changed")
        receipt = self._create_receipt(frozen, effect, response)
        fields: Obj = {}

        def capture(snapshot: DraftSnapshot) -> None:
            fields["draft_revision"] = snapshot.model_dump(mode="json")

        io = _DraftExchange(
            self._client,
            frozen.grant_id,
            frozen.account,
            str(call.invocation),
            fence,
            offer_approval=False,
        )
        with workspace_attempts(
            GMAIL_WRITE_POLICY.max_attempts,
            seconds=GMAIL_WRITE_POLICY.operation_seconds,
        ):
            receipt = await self._readback(io, effect, receipt, capture)
        fields["draft_receipt"] = receipt.model_dump(mode="json")
        return fields

    async def _readback(
        self,
        io: _DraftExchange,
        effect: FrozenCompose,
        receipt: DraftWriteReceipt,
        capture_draft: Callable[[DraftSnapshot], None] | None,
    ) -> DraftWriteReceipt:
        try:
            return await self._verify(io, effect, receipt, capture_draft)
        except (Exception, asyncio.CancelledError) as exc:
            # The acknowledgement is durable even if readback is unavailable.
            reason = (
                exc.kind
                if isinstance(exc, WorkspaceError)
                and re.fullmatch(r"[a-z][a-z0-9_]{0,95}", exc.kind)
                else "readback_unavailable"
            )
            return receipt.with_readback(reason)

    async def _verify(
        self,
        io: _DraftExchange,
        effect: FrozenCompose,
        receipt: DraftWriteReceipt,
        capture_draft: Callable[[DraftSnapshot], None] | None,
    ) -> DraftWriteReceipt:
        await io.fence()
        live = await _draft(io, receipt.new_draft_id)
        rev = live.observation
        if (
            receipt.new_message_id is not None
            and receipt.new_message_id != rev.message_id
        ) or (
            receipt.new_thread_id is not None and receipt.new_thread_id != rev.thread_id
        ):
            raise WorkspaceError("draft_changed")
        quote, snapshot = await asyncio.to_thread(
            _verify_content, effect, live, io.account
        )
        await io.fence()
        if capture_draft is not None:
            capture_draft(snapshot)
        return receipt.with_readback(
            None,
            new_message_id=rev.message_id,
            new_thread_id=rev.thread_id,
            new_digest=rev.digest,
            new_link=rev.link or receipt.new_link,
            generated_quote=quote,
        )

    async def _create(
        self, io: _DraftExchange, frozen: FrozenWorkspaceWrite, effect: FrozenCompose
    ) -> DraftWriteReceipt:
        content = effect.content
        attachments: list[Obj] = []
        for slot, file in enumerate(effect.files, 1):
            data = await self._files.read(frozen.action_id, slot, file)
            attachments.append(
                {
                    "filename": file.filename,
                    "mimeType": file.media_type,
                    "content": base64.b64encode(data).decode("ascii"),
                }
            )
        args: Obj = {
            "to": [m.address for m in content.to],
            "cc": [m.address for m in content.cc],
            "bcc": [m.address for m in content.bcc],
            "subject": content.subject,
            "body": content.body_text,
            "includeSignature": False,
            "attachments": attachments,
        }
        reply = content.reply_to
        if reply:
            args["replyToMessageId"] = reply.parent_message_id

        async def fresh() -> None:
            await self._check_reply_parent(io, effect)

        result = await io.call("create_draft", args, preflight=fresh, write=True)
        return self._create_receipt(frozen, effect, result)

    @staticmethod
    def _create_receipt(
        frozen: FrozenWorkspaceWrite, effect: FrozenCompose, result: Obj
    ) -> DraftWriteReceipt:
        try:
            did = provider_id(result, "id")
            mid = provider_id(result, "messageId") if "messageId" in result else None
            thread = provider_id(result, "threadId") if "threadId" in result else None
        except _PARSE_ERRORS:
            raise WorkspaceError("uncertain") from None
        now = datetime.now(UTC)
        return DraftWriteReceipt(
            action_id=frozen.action_id,
            grant_id=frozen.grant_id,
            account=frozen.account,
            acknowledged_at=now,
            observed_at=now,
            verification="unverified",
            reason="readback_pending",
            old_draft_id=None,
            old_message_id=None,
            old_digest=None,
            old_thread_id=None,
            old_link=None,
            old_observed_at=None,
            new_draft_id=did,
            new_message_id=mid,
            new_digest=None,
            new_thread_id=thread,
            new_link=workspace_link(
                result.get("viewUrl"), "gmail", mid, account=frozen.account
            )
            if mid
            else None,
            files=effect.files,
            generated_quote=None,
        )

    async def _check_reply_parent(
        self, io: _DraftExchange, effect: FrozenCompose
    ) -> None:
        reply = effect.content.reply_to
        if reply is None:
            return
        parent = await _parent(io, reply.thread_id, reply.parent_message_id)
        if (
            parent.rfc_id != reply.parent_rfc822_message_id
            or parent.references != effect.references
            or not reply_subject_matches(effect.content.subject, parent.subject)
            or (_digest(parent.quote.encode()) if parent.quote is not None else None)
            != effect.quote_digest
        ):
            raise WorkspaceError("reply_parent_changed", known_no_effect=True)
