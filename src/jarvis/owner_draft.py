"""Inspected owner drafts, file slots and the exact MIME for a reviewed edit."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from email import policy
from email.errors import MessageError
from email.header import Header
from email.headerregistry import Address
from email.message import EmailMessage
from email.parser import BytesParser
from typing import Annotated, Literal, cast
from uuid import UUID

from llm_tools import canonical_json_bytes
from pydantic import BaseModel, ConfigDict, Field

from jarvis.gmail_drafts import (
    EditorSnapshot,
    decode_raw,
    provider_id,
    provider_labels,
    workspace_draft_content,
)
from jarvis.mail_files import MAIL_MAX_BYTES, MAIL_MAX_FILES, MailFile, Sha256
from jarvis.mail_revisions import EditableDraft
from jarvis.workspace_write_models import Mailbox
from jarvis.write_tools import GMAIL_WRITE_POLICY

_MIME_ERRORS = (ValueError, TypeError, UnicodeError, MessageError, LookupError)


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Keep(_Closed):
    keep: Annotated[int, Field(strict=True, ge=1, le=MAIL_MAX_FILES)]
    sha256: Sha256


class Upload(_Closed):
    upload: Annotated[int, Field(strict=True, ge=0, lt=MAIL_MAX_FILES)]


class EditCommand(_Closed):
    kind: Literal["save"]
    base: Sha256
    to: Annotated[tuple[Mailbox, ...], Field(max_length=50)]
    cc: Annotated[tuple[Mailbox, ...], Field(max_length=50)]
    bcc: Annotated[tuple[Mailbox, ...], Field(max_length=50)]
    subject: Annotated[str, Field(max_length=998)]
    body: Annotated[str, Field(max_length=100_000)]
    files: Annotated[tuple[Keep | Upload, ...], Field(max_length=MAIL_MAX_FILES)]


class MailError(Exception):
    """Only classified, content-free facts cross the home API boundary."""

    def __init__(
        self,
        reason: str,
        *,
        uncertain: bool = False,
        acknowledged_id: str | None = None,
        retry_after: str | None = None,
    ):
        super().__init__(reason)
        self.reason = reason
        self.uncertain = uncertain
        self.acknowledged_id = acknowledged_id
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class LiveDraft:
    target: EditableDraft
    workspace_grant: UUID
    message_id: str
    raw_digest: str
    snapshot: EditorSnapshot = field(repr=False)
    quote: str | None = field(repr=False)
    parts: tuple[bytes, ...] = field(repr=False)
    semantic_digest: str

    @property
    def body(self) -> str:
        return self.snapshot.body_text.removesuffix(self.quote or "")


@dataclass(frozen=True, slots=True)
class PreparedMail:
    source: LiveDraft
    kind: Literal["save", "send"]
    mime: bytes = field(repr=False)
    semantic_digest: str


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _semantic(snapshot: EditorSnapshot, thread_id: str) -> str:
    return _digest(
        canonical_json_bytes(
            ["owner-mail-v1", thread_id, snapshot.model_dump(mode="json")]
        )
    )


def inspect_draft(
    target: EditableDraft, workspace_grant: UUID, payload: dict[str, object]
) -> LiveDraft:
    nested = payload.get("message")
    if not isinstance(nested, dict) or payload.get("id") != target.draft_id:
        raise MailError("provider_error")
    nested = cast(dict[str, object], nested)
    message_id = provider_id(nested, "id")
    thread_id = provider_id(nested, "threadId")
    if thread_id != target.thread_id:
        raise MailError("draft_changed")
    labels = provider_labels(nested)
    if "DRAFT" not in labels or labels.intersection({"SENT", "TRASH"}):
        raise MailError("draft_changed")
    try:
        raw = decode_raw(nested.get("raw"))
        message = BytesParser(policy=policy.default).parsebytes(raw)
        snapshot, parts = workspace_draft_content(message, target.account, editor=True)
        if not isinstance(snapshot, EditorSnapshot):
            raise ValueError("invalid owner draft representation")
        if any(
            len(message.get_all(header, [])) > 1 for header in ("Date", "Message-ID")
        ):
            raise ValueError("ambiguous draft header")
    except _MIME_ERRORS:
        raise MailError("unrepresentable_draft_mime") from None
    body = snapshot.body_text
    suffix = target.quote if target.quote and body.endswith(target.quote) else None
    return LiveDraft(
        target,
        workspace_grant,
        message_id,
        _digest(raw),
        snapshot,
        suffix,
        parts,
        _semantic(snapshot, thread_id),
    )


def prepare(
    live: LiveDraft,
    edit: EditCommand | None,
    files: tuple[tuple[MailFile, bytes], ...],
) -> PreparedMail:
    source = live.snapshot
    if (
        edit is not None
        and source.in_reply_to is not None
        and edit.subject != source.subject
    ):
        raise MailError("invalid_reply_subject")
    if edit is None and not (source.to or source.cc or source.bcc):
        raise MailError("invalid_envelope")
    if (
        len(files) > MAIL_MAX_FILES
        or sum(len(data) for _, data in files) > MAIL_MAX_BYTES
    ):
        raise MailError("too_large")
    try:
        desired = source
        if edit is not None:
            desired = EditorSnapshot.model_validate(
                {
                    **source.model_dump(),
                    **edit.model_dump(include={"to", "cc", "bcc", "subject"}),
                    "body_text": edit.body.replace("\r\n", "\n").replace("\r", "\n")
                    + (live.quote or ""),
                    "files": tuple(meta for meta, _ in files),
                }
            )
        message = EmailMessage(policy=policy.SMTP.clone(refold_source="none"))
        for key, recipients in (
            ("From", (Mailbox(name=source.sender_name, address=source.sender),)),
            ("To", desired.to),
            ("Cc", desired.cc),
            ("Bcc", desired.bcc),
        ):
            if not recipients:
                continue
            values: list[str] = []
            for mailbox in recipients:
                local, _, domain = mailbox.address.rpartition("@")
                addr = Address(username=local, domain=domain)
                if mailbox.name:
                    name = Header(
                        mailbox.name, charset="utf-8", header_name=key
                    ).encode(linesep="\r\n")
                    values.append(f"{name} <{addr.addr_spec}>")
                else:
                    values.append(addr.addr_spec)
            message.set_raw(key, ",\r\n ".join(values))
        message.set_raw(
            "Subject",
            Header(desired.subject, charset="utf-8", header_name="Subject").encode(
                linesep="\r\n"
            ),
        )
        if source.in_reply_to is not None:
            message["In-Reply-To"] = source.in_reply_to
        if source.references:
            message["References"] = " ".join(source.references)
        message.set_content(
            desired.body_text.encode(),
            maintype="text",
            subtype="plain",
            cte="base64",
            params={"charset": "utf-8"},
        )
        for file, data in files:
            if file.size_bytes != len(data) or file.sha256 != _digest(data):
                raise MailError("invalid_file")
            maintype, subtype = file.media_type.split("/", 1)
            message.add_attachment(
                data, maintype=maintype, subtype=subtype, filename=file.filename
            )
        mime = message.as_bytes()
        if len(mime) > GMAIL_WRITE_POLICY.mime_bytes:
            raise MailError("too_large")
        # The email encoder can refold headers, filenames and display names.
        # Refuse any loss before sending, including in unmodified retained parts.
        observed, _ = workspace_draft_content(
            BytesParser(policy=policy.default).parsebytes(mime),
            source.sender,
            editor=True,
        )
        if observed != desired:
            raise MailError("invalid_envelope")
    except _MIME_ERRORS:
        raise MailError("invalid_envelope") from None
    return PreparedMail(
        live,
        "send" if edit is None else "save",
        mime,
        _semantic(desired, live.target.thread_id),
    )
