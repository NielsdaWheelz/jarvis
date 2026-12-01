"""Verify a submitted original and stream its bytes to a Nexus import session."""

from __future__ import annotations

import tempfile
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from jarvis._thread_io import joined_thread
from jarvis.attachments import AttachmentStore, CustodyConflict
from jarvis.library_contract import LibraryError
from jarvis.workspace_mcp import WorkspaceError, workspace_attempts

if TYPE_CHECKING:
    from jarvis.workspace_reads import WorkspaceReads


def storage_origin(value: str) -> str:
    uri = urlsplit(value)
    if (
        not uri.hostname
        or (
            uri.scheme != "https"
            and not (uri.scheme == "http" and uri.hostname in {"127.0.0.1", "::1"})
        )
        or uri.username is not None
        or uri.password is not None
        or uri.path not in {"", "/"}
        or uri.query
        or uri.fragment
        or (uri.port is not None and uri.port < 1)
    ):
        raise ValueError("invalid Nexus object-storage origin")
    host = uri.hostname
    authority = f"[{host}]" if ":" in host else host
    port = uri.port
    if port and port != (443 if uri.scheme == "https" else 80):
        authority += f":{port}"
    return f"{uri.scheme}://{authority}"


class LibraryFiles:
    def __init__(
        self,
        client: httpx.AsyncClient,
        storage: str | None,
        attachments: AttachmentStore | None,
        google_read: WorkspaceReads | None,
        current_google_grant: Callable[[], UUID | None],
        count: Callable[[int], None],
    ) -> None:
        self.client = client
        self.storage = storage_origin(storage) if storage else None
        self.attachments, self.google_read, self.current_google_grant = (
            attachments,
            google_read,
            current_google_grant,
        )
        self.count = count

    async def descriptor(self, submission: UUID) -> dict[str, Any]:
        record = (
            await self.attachments.inspect(submission) if self.attachments else None
        )
        if (
            record is None
            or record.source_kind not in {"web", "discord"}
            or record.sha256 is None
            or record.size_bytes is None
            or not record.filename
        ):
            raise LibraryError(404, "submission_unavailable")
        mime = str(record.media_type or "").split(";", 1)[0].lower()
        if mime not in {"application/pdf", "application/epub+zip"}:
            raise LibraryError(422, "unsupported_submission_type")
        return dict(
            attachment_id=str(submission),
            filename=record.filename,
            content_type=mime,
            size_bytes=record.size_bytes,
            sha256=record.sha256,
        )

    @asynccontextmanager
    async def open_original(
        self, args: dict[str, Any], identifier: UUID
    ) -> AsyncIterator[BinaryIO]:
        if self.attachments is None or not self.storage:
            raise LibraryError(503, "submission_transport_unavailable")
        attachment_id = UUID(args["attachment_id"])
        try:
            original, stream = await self.attachments.open_pending(attachment_id)
        except CustodyConflict as exc:
            if str(exc) != "Filed":
                raise LibraryError(404, "submission_unavailable") from None
        except FileNotFoundError:
            raise LibraryError(404, "submission_unavailable") from None
        except OSError as exc:
            if exc.errno is None:
                raise LibraryError(422, "submission_bytes_changed") from None
            raise LibraryError(503, "submission_io_unavailable") from None
        else:
            with stream:
                if (original.size_bytes, original.sha256) != (
                    args["size_bytes"],
                    args["sha256"],
                ):
                    raise LibraryError(422, "submission_bytes_changed")
                yield stream
            return
        record = await self.attachments.inspect(attachment_id)
        reader = self.google_read
        if (
            record is None
            or not record.drive_file_id
            or not record.drive_subject
            or reader is None
        ):
            raise LibraryError(404, "submission_unavailable")
        if (
            record.drive_subject != reader.subject
            or reader.grant_id is None
            or reader.grant_id != self.current_google_grant()
        ):
            raise LibraryError(403, "drive_grant_unavailable")

        async def require_grant() -> None:
            if self.current_google_grant() != reader.grant_id:
                raise WorkspaceError("grant_unavailable")

        with tempfile.TemporaryDirectory() as private:
            with workspace_attempts(16, seconds=120) as spent:
                try:
                    file = await reader.drive_file(
                        record.drive_subject,
                        record.drive_file_id,
                        None,
                        destination=Path(private) / "original",
                        maximum=args["size_bytes"],
                        invocation_id=str(identifier),
                        before_send=require_grant,
                    )
                except WorkspaceError as exc:
                    if exc.kind == "not_found":
                        raise LibraryError(404, "submission_unavailable") from None
                    if exc.kind in {"too_large", "explicit_export_required"}:
                        raise LibraryError(422, "submission_bytes_changed") from None
                    raise LibraryError(503, "drive_original_unavailable") from None
                finally:
                    self.count(spent.attempts)
            if (file.size, file.sha256, file.media_type) != (
                args["size_bytes"],
                args["sha256"],
                args["content_type"],
            ):
                raise LibraryError(422, "submission_bytes_changed")
            with file.path.open("rb") as stream:
                yield stream

    async def put(
        self, upload: dict[str, Any], args: dict[str, Any], stream: BinaryIO
    ) -> None:
        try:
            url = upload["url"]
            if not isinstance(url, str):
                raise ValueError
            uri = urlsplit(url)
            actual = storage_origin(f"{uri.scheme}://{uri.netloc}")
            if (
                self.storage is None
                or actual != self.storage
                or uri.fragment
                or upload["headers"] != {"Content-Type": args["content_type"]}
            ):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise LibraryError(503, "invalid_storage_destination") from None

        async def chunks() -> AsyncIterator[bytes]:
            while chunk := await joined_thread(stream.read, 256 * 1024):
                yield chunk

        # Build the storage request without the API client's ambient headers.
        request = httpx.Request(
            "PUT",
            upload["url"],
            headers={
                "Content-Type": args["content_type"],
                "Content-Length": str(args["size_bytes"]),
            },
            content=chunks(),
        )
        self.count(1)
        try:
            response = await self.client.send(
                request, auth=None, follow_redirects=False, stream=True
            )
            try:
                if not 200 <= response.status_code < 300:
                    raise LibraryError(503, "storage_upload_unconfirmed")
            finally:
                await response.aclose()
        except httpx.HTTPError:
            raise LibraryError(503, "storage_upload_unconfirmed") from None
