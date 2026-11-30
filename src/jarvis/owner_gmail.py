"""The human client's fixed, same-draft Gmail REST operations and MIME codec."""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Callable
from typing import Literal, cast
from urllib.parse import quote
from uuid import UUID

import httpx
from llm_tools import canonical_json_bytes

from jarvis.connectors import (
    GoogleCredentialDefect,
    GoogleTokenManager,
    provider_array,
    provider_json_body,
    provider_object,
    provider_string,
)
from jarvis.gmail_drafts import (
    provider_id,
    provider_labels,
)
from jarvis.mail_revisions import EditableDraft
from jarvis.owner_draft import LiveDraft, MailError, PreparedMail, inspect_draft
from jarvis.read_tools import ConnectorFailure
from jarvis.workspace_enrollment import OWNER_DRAFT_SCOPES, WorkspaceEnrollment
from jarvis.workspace_mcp import WorkspaceError
from jarvis.write_tools import GMAIL_WRITE_POLICY

_API = "https://gmail.googleapis.com/gmail/v1/users/me/drafts"
_UPLOAD = "https://gmail.googleapis.com/upload/gmail/v1/users/me/drafts"


class OwnerGmail:
    def __init__(
        self,
        http: httpx.AsyncClient,
        human: GoogleTokenManager,
        workspace_identity: Callable[[], WorkspaceEnrollment | None],
    ):
        if human.human_product != "gmail":
            raise ValueError("owner draft adapter requires a standard mail client")
        self._http = http
        self._human = human
        self._workspace = workspace_identity

    def _identity(self, target: EditableDraft) -> tuple[WorkspaceEnrollment, UUID]:
        try:
            human = self._human.enrollment()
            workspace = self._workspace()
        except (GoogleCredentialDefect, WorkspaceError, OSError, ValueError):
            raise MailError("reconnect_required") from None
        if (
            human is None
            or workspace is None
            or human.scopes != OWNER_DRAFT_SCOPES
            or human.subject != workspace.subject
            or human.subject != target.google_sub
            or human.account.casefold() != workspace.account.casefold()
            or human.account != target.account
        ):
            raise MailError("reconnect_required")
        return human, workspace.grant_id

    def grant(self, target: EditableDraft) -> UUID:
        return self._identity(target)[0].grant_id

    def require_current(
        self, target: EditableDraft, grant_id: UUID, workspace_grant: UUID
    ) -> None:
        human, workspace = self._identity(target)
        if human.grant_id != grant_id or workspace != workspace_grant:
            raise MailError("reconnect_required")

    async def _token(self, grant_id: UUID, rejected: str | None = None) -> str:
        try:
            return (await self._human.credential(grant_id, rejected)).access_token
        except (GoogleCredentialDefect, OSError, ValueError):
            raise MailError("reconnect_required") from None
        except WorkspaceError as exc:
            reason = {"rate_limited": "rate_limited", "temporary": "temporary"}.get(
                exc.kind, "reconnect_required"
            )
            raise MailError(reason) from None

    async def _request(
        self,
        method: Literal["GET", "PUT", "POST"],
        url: str,
        token: str,
        *,
        params: dict[str, str],
        content_type: str | None = None,
        content: bytes | None = None,
    ) -> dict[str, object]:
        writing = method != "GET"
        limit = (
            GMAIL_WRITE_POLICY.metadata_bytes
            if writing
            else GMAIL_WRITE_POLICY.raw_bytes
        )
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        if content_type is not None:
            headers["Content-Type"] = content_type
        try:
            async with (
                asyncio.timeout(60),
                self._http.stream(
                    method,
                    url,
                    params=params,
                    headers=headers,
                    content=content,
                    follow_redirects=False,
                    timeout=httpx.Timeout(60, connect=5),
                ) as response,
            ):
                status = response.status_code
                if status == 401:
                    raise MailError("reconnect_required")
                if status == 429:
                    raise MailError(
                        "rate_limited", retry_after=response.headers.get("Retry-After")
                    )
                if status == 404:
                    raise MailError("draft_missing")
                if status in {400, 413, 422}:
                    raise MailError(
                        "too_large" if status == 413 else "invalid_envelope"
                    )
                if status not in {200, 403}:
                    raise MailError("temporary", uncertain=writing)
                try:
                    result = await provider_json_body(
                        response,
                        attempts=1,
                        maximum=limit
                        if status == 200
                        else GMAIL_WRITE_POLICY.metadata_bytes,
                    )
                except ConnectorFailure as exc:
                    if status == 403:
                        raise MailError("permission_denied") from None
                    reason = (
                        "too_large"
                        if exc.code == "provider_response_too_large"
                        else "provider_error"
                    )
                    raise MailError(reason, uncertain=writing) from None
                if status == 403:
                    # Gmail also returns some quota rejections as 403.
                    try:
                        error = provider_object(result.get("error"), "error")
                        details = provider_array(error.get("errors"), "errors")
                        reasons: set[str] = {
                            provider_string(provider_object(item, "detail"), "reason")
                            for item in details
                        }
                    except ValueError:
                        reasons = set()
                    if reasons.intersection(
                        {
                            "rateLimitExceeded",
                            "userRateLimitExceeded",
                            "dailyLimitExceeded",
                        }
                    ):
                        raise MailError(
                            "rate_limited",
                            retry_after=response.headers.get("Retry-After"),
                        )
                    raise MailError("permission_denied")
                return result
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise MailError("temporary") from None
        except (httpx.HTTPError, TimeoutError, OSError):
            raise MailError("temporary", uncertain=writing) from None
        except (UnicodeError, ValueError, RecursionError):
            raise MailError("provider_error", uncertain=writing) from None

    async def read(self, target: EditableDraft, grant_id: UUID) -> LiveDraft:
        human, workspace = self._identity(target)
        if human.grant_id != grant_id:
            raise MailError("reconnect_required")
        path = _draft_path(target)
        rejected = None
        while True:
            token = await self._token(grant_id, rejected)
            self.require_current(target, grant_id, workspace)
            try:
                result = await self._request(
                    "GET",
                    f"{_API}/{path}",
                    token,
                    params={
                        "format": "raw",
                        "fields": "id,message(id,threadId,labelIds,raw)",
                    },
                )
                break
            except MailError as exc:
                self.require_current(target, grant_id, workspace)
                if exc.reason != "reconnect_required" or rejected is not None:
                    raise
                rejected = token
        try:
            live = await asyncio.to_thread(inspect_draft, target, workspace, result)
        except (ValueError, TypeError):
            raise MailError("provider_error") from None
        self.require_current(target, grant_id, workspace)
        return live

    async def write(self, grant_id: UUID, prepared: PreparedMail) -> str:
        target = prepared.source.target
        send = prepared.kind == "send"
        path = _draft_path(target)
        metadata = canonical_json_bytes(
            {"id": target.draft_id, "message": {"threadId": target.thread_id}}
        )
        boundary = "jarvis-" + secrets.token_hex(16)
        payload = (
            f"--{boundary}\r\n".encode()
            + b"Content-Type: application/json; charset=UTF-8\r\n\r\n"
            + metadata
            + f"\r\n--{boundary}\r\nContent-Type: message/rfc822\r\n\r\n".encode()
            + prepared.mime
            + f"\r\n--{boundary}--\r\n".encode()
        )
        if len(payload) > 36 * 1024 * 1024:
            raise MailError("too_large")
        token = await self._token(grant_id)
        self.require_current(target, grant_id, prepared.source.workspace_grant)
        result = await self._request(
            "POST" if send else "PUT",
            f"{_UPLOAD}/send" if send else f"{_UPLOAD}/{path}",
            token,
            params={
                "uploadType": "multipart",
                "fields": "id,threadId,labelIds"
                if send
                else "id,message(id,threadId,labelIds)",
            },
            content_type=f"multipart/related; boundary={boundary}",
            content=payload,
        )
        msg = result if send else result.get("message")
        if not isinstance(msg, dict):
            raise MailError("provider_error", uncertain=True)
        msg = cast(dict[str, object], msg)
        try:
            accepted = provider_id(msg, "id")
        except ValueError:
            raise MailError("provider_error", uncertain=True) from None
        try:
            labels: frozenset[str] = provider_labels(msg)
        except ValueError:
            labels = frozenset()
        if (
            (send and accepted == prepared.source.message_id)
            or msg.get("threadId") != target.thread_id
            or ("SENT" if send else "DRAFT") not in labels
            or ("DRAFT" if send else "SENT") in labels
            or "TRASH" in labels
            or (not send and result.get("id") != target.draft_id)
        ):
            raise MailError("provider_error", uncertain=True, acknowledged_id=accepted)
        return accepted


def _draft_path(target: EditableDraft) -> str:
    if (
        not target.draft_id
        or target.draft_id in {".", ".."}
        or len(target.draft_id.encode()) > 1024
    ):
        raise MailError("draft_changed")
    return quote(target.draft_id, safe="")
