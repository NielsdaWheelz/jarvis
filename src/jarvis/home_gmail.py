"""Download an observed Gmail file through the original agent grant."""

from collections.abc import Awaitable, Callable
from html import escape
from typing import Annotated
from uuid import UUID, uuid5

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import HTMLResponse

from jarvis.attachments import AttachmentStore
from jarvis.home_file_content import download_headers
from jarvis.read_tools import ATTACHMENT_OPERATION_SECONDS
from jarvis.workspace_enrollment import WorkspaceEnrollment
from jarvis.workspace_mcp import WorkspaceError, workspace_attempts
from jarvis.workspace_reads import WORKSPACE_READ_ATTEMPTS, WorkspaceReads


def mount_gmail_files(
    app: FastAPI,
    reads: WorkspaceReads | None,
    attachments: AttachmentStore,
    enrollment: Callable[[], Awaitable[WorkspaceEnrollment | None]],
) -> None:
    async def file(
        invocation_id: UUID,
        request: Request,
        download_invocation: Annotated[
            UUID | None, Header(alias="X-Jarvis-Invocation")
        ] = None,
    ) -> Response:
        grant = await enrollment()
        if (
            reads is None
            or grant is None
            or reads.grant_id != grant.grant_id
            or reads.account != grant.account
        ):
            raise HTTPException(404, "gmail file unavailable")
        receipt = await attachments.workspace_download(
            invocation_id, account=grant.account, grant_id=grant.grant_id
        )
        if receipt is None:
            raise HTTPException(404, "gmail file unavailable")
        mail, observed = receipt
        if request.method == "GET":
            name = escape(observed.name)
            download_id = uuid5(invocation_id, f"{grant.grant_id}:{observed.sha256}")
            return HTMLResponse(
                '<!doctype html><html lang="en"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                '<link rel="stylesheet" href="/static/home/home.css">'
                '<script type="module" src="/static/home/gmail-download.js"></script>'
                f'<title>{name}</title><body id="gmail-download"><main><h1>{name}</h1>'
                f"<p>gmail attachment · {observed.size:,} bytes</p>"
                f'<form method="post" data-invocation="{download_id}">'
                "<button disabled>download from gmail</button>"
                "</form>"
                "<noscript>enable javascript to download this file.</noscript>"
                '<section id="workspace-approval" aria-live="polite" hidden></section>'
                '<p id="download-status" role="status"></p>'
                f'<a id="save-file" data-size="{observed.size}" '
                f'download="{name}" hidden>'
                "save file</a></main>",
                headers={
                    "Content-Security-Policy": "default-src 'none'; "
                    "script-src 'self'; connect-src 'self'; style-src 'self'; "
                    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
                },
            )

        if download_invocation is None:
            raise HTTPException(422, "missing download request id")

        async def current() -> None:
            if await enrollment() != grant:
                raise WorkspaceError("grant_unavailable")

        try:
            with workspace_attempts(
                WORKSPACE_READ_ATTEMPTS, seconds=ATTACHMENT_OPERATION_SECONDS
            ):
                part = await reads.original(
                    mail,
                    observed,
                    invocation_id=str(download_invocation),
                    before_send=current,
                )
            await current()
        except WorkspaceError as exc:
            if exc.kind == "approval_pending":
                return Response(status_code=202)
            if exc.kind in {"grant_unavailable", "not_found"}:
                raise HTTPException(404, "gmail file unavailable") from None
            if exc.kind == "source_changed":
                raise HTTPException(409, "the observed gmail file changed") from None
            if exc.kind == "raw_parts_unavailable":
                raise HTTPException(
                    422,
                    "google cannot return the original for this message. "
                    "you can attach your copy to the chat.",
                ) from None
            status = {
                "forbidden": 403,
                "scope_missing": 403,
                "policy_block": 403,
                "denied": 403,
                "cancelled": 409,
                "rate_limited": 429,
                "temporary": 503,
            }.get(exc.kind, 502)
            raise HTTPException(
                status, {"kind": exc.kind, **exc.diagnostics()}
            ) from None
        if (
            part.content is None
            or part.sha256 != observed.sha256
            or part.selector != observed.part_id
            or len(part.content) != observed.size
        ):
            raise HTTPException(409, "the observed gmail file changed")
        return Response(
            part.content,
            media_type="application/octet-stream",
            headers=download_headers(
                observed.name, "application/octet-stream", observed.size
            ),
        )

    app.add_api_route(
        "/gmail/attachments/{invocation_id}", file, methods=["GET", "POST"]
    )
