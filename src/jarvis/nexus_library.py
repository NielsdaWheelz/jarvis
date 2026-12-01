"""Jarvis's fixed-route connection to an enrolled Nexus library account."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Literal, cast
from urllib.parse import quote, unquote, urlsplit
from uuid import UUID

import httpx
from llm_tools import RecoveryRequired, ToolId, ToolResult, canonical_json_bytes
from pydantic import BaseModel
from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert

from jarvis._thread_io import joined_thread
from jarvis.actions import StoredAction, complete_local_action, local_mutation
from jarvis.attachments import AttachmentStore, CustodyConflict
from jarvis.db import nexus_library_command
from jarvis.library_contract import (
    READ_ROUTES,
    FilingContext,
    ImportStatus,
    LibraryFailure,
    LibraryReceipt,
)
from jarvis.workspace_mcp import WorkspaceError, workspace_attempts

if TYPE_CHECKING:
    from jarvis.workspace_reads import WorkspaceReads

from jarvis._stream import read_body
from jarvis.nexus_work import nexus_origin
from jarvis.ownership import Database

# The backend owns each reader's exact locator/arrival codec.
_READER_ROOTS = {
    "media",
    "notes",
    "pages",
    "libraries",
    "librarian",
    "authors",
    "highlights",
    "feeds",
    "podcasts",
    "x",
    "oracle",
}


_attempts: ContextVar[list[int] | None] = ContextVar(
    "nexus_library_attempts", default=None
)


@contextmanager
def library_attempts() -> Iterator[list[int]]:
    count = [0]
    token = _attempts.set(count)
    try:
        yield count
    finally:
        _attempts.reset(token)


def _count(n: int = 1) -> None:
    if (meter := _attempts.get()) is not None:
        meter[0] += n


class LibraryPending(RecoveryRequired):
    """An admitted command still needs reconciliation under its original ID."""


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
    return value.rstrip("/")


class LibraryError(Exception):
    def __init__(
        self, status: int, code: str, *, receipt: dict[str, Any] | None = None
    ) -> None:
        super().__init__(code)
        self.status, self.code, self.receipt = status, code, receipt


class LibraryStore:
    def __init__(
        self,
        database: Database,
        scope: str,
        client: httpx.AsyncClient,
        origin: str,
        token: str,
        account_id: str,
        *,
        tier: Literal["read", "curate"],
        storage: str | None = None,
        attachments: AttachmentStore | None = None,
        google_read: WorkspaceReads | None = None,
        current_google_grant: Callable[[], UUID | None] = lambda: None,
    ) -> None:
        self.db, self.scope, self.client = database, scope, client
        self.origin = nexus_origin(origin)
        self._headers = {
            "Authorization": "Bearer " + token,
            "Cache-Control": "no-store",
        }
        self.account_id = str(UUID(account_id))
        self.grant_id: str | None = None
        self.tier = tier
        self.integration: str | None = None
        self.notify_home_work: Callable[[], None] = lambda: None
        self.home_retry_at: datetime | None = datetime.now(UTC)
        self.storage = storage_origin(storage) if storage else None
        self.attachments, self.google_read, self.current_google_grant = (
            attachments,
            google_read,
            current_google_grant,
        )

    async def _request(
        self,
        method: Literal["GET", "POST"],
        path: str,
        body: dict[str, Any] | None = None,
        *,
        query: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        _count()
        try:
            async with self.client.stream(
                method,
                self.origin + "/api/integrations/jarvis/library" + path,
                headers=self._headers,
                json=body,
                params=query,
                follow_redirects=False,
                timeout=15,
            ) as reply:
                raw = await read_body(
                    reply.aiter_bytes(),
                    131072,
                    LibraryError(503, "nexus_response_too_large"),
                )
                status = reply.status_code
        except httpx.HTTPError:
            raise LibraryError(503, "nexus_unavailable") from None
        try:
            envelope = json.loads(raw)
        except (ValueError, RecursionError):
            envelope = None
        if isinstance(envelope, dict):
            frame = cast(dict[str, Any], envelope)
            payload = frame.get("data")
            if 200 <= status < 300 and isinstance(payload, dict):
                return status, cast(dict[str, Any], payload)
            raw_error = frame.get("error")
            err = cast(dict[str, Any], raw_error) if isinstance(raw_error, dict) else {}
            if isinstance(err.get("code"), str):
                details = err.get("details")
                receipt = (
                    cast(dict[str, Any], details).get("receipt")
                    if isinstance(details, dict)
                    else None
                )
                raise LibraryError(
                    status,
                    err["code"],
                    receipt=cast(dict[str, Any], receipt)
                    if isinstance(receipt, dict)
                    else None,
                )
        raise LibraryError(
            status if status in {401, 403, 404, 409, 422} else 503,
            "invalid_nexus_response",
        )

    async def verify(self) -> None:
        if self.grant_id is not None:
            return
        _, identity = await self._request("GET", "/account")
        try:
            actual = str(UUID(identity["account_id"]))
            grant = str(UUID(identity["grant_id"]))
            integration = identity["integration"]
        except (KeyError, TypeError, ValueError, AttributeError):
            raise LibraryError(503, "invalid_nexus_identity") from None
        if actual != self.account_id or integration not in {
            "jarvis-library-read",
            "jarvis-library-curate",
        }:
            raise LibraryError(403, "nexus_library_account_mismatch")
        if integration != "jarvis-library-" + self.tier:
            raise LibraryError(403, "nexus_library_tier_mismatch")
        self.grant_id = grant
        self.integration = integration

    async def read(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        await self.verify()
        _, page = await self._request("POST", READ_ROUTES[tool], args)
        return page

    def _same_account(self, slot: dict[str, Any]) -> bool:
        return (
            slot.get("kind") == "nexus"
            and slot.get("state") == "available"
            and slot.get("account_id") == self.account_id
        )

    def reader_href(self, path: object) -> str:
        if (
            not isinstance(path, str)
            or len(path) > 8192
            or not path.startswith("/")
            or path.startswith("//")
        ):
            raise LibraryError(503, "invalid_reader_destination")
        parsed = urlsplit(path)
        if (
            parsed.netloc
            or parsed.scheme
            or parsed.path.split("/")[1] not in _READER_ROOTS
            or any(
                segment in {".", ".."} for segment in unquote(parsed.path).split("/")
            )
            or any(char in unquote(path) for char in ("\\", "\x00", "\r", "\n"))
        ):
            raise LibraryError(503, "invalid_reader_destination")
        return self.origin + path

    async def resolve(self, slot: dict[str, Any]) -> dict[str, Any]:
        unavailable = {"kind": "nexus", "state": "unavailable"}
        if not self._same_account(slot) or not isinstance(slot.get("target"), dict):
            return unavailable
        try:
            await self.verify()
            _, data = await self._request(
                "POST", "/resolve", {"target": slot["target"]}
            )
            if data.get("state") == "unavailable":
                return unavailable
            state = {"exact": "exact", "whole_source": "changed_location"}.get(
                str(data.get("state"))
            )
            if state is None:
                raise LibraryError(503, "invalid_nexus_response")
            can_file = False
            if self.integration == "jarvis-library-curate" and (
                media := slot.get("filing_media_ref")
            ):
                try:
                    # A narrow citation can remain visible after parent access is lost.
                    await self.context(media, None)
                    can_file = True
                except LibraryError:
                    pass
            return {
                "kind": "nexus",
                "state": state,
                "title": slot["title"],
                "location_label": slot.get("location_label"),
                "href": self.reader_href(data.get("href")),
                "can_file": can_file,
            }
        except LibraryError as exc:
            if exc.status in {401, 403, 404}:
                return unavailable
            return {"kind": "nexus", "state": "temporary_failure"}

    async def filing_context(
        self, slot: dict[str, Any], original_command_id: str | None = None
    ) -> dict[str, Any]:
        if not self._same_account(slot) or not slot.get("filing_media_ref"):
            raise LibraryError(404, "source_unavailable")
        await self._require_filing_source(slot)
        return await self.context(slot["filing_media_ref"], original_command_id)

    async def _require_filing_source(self, slot: dict[str, Any]) -> None:
        if not self._same_account(slot) or not slot.get("filing_media_ref"):
            raise LibraryError(404, "source_unavailable")
        await self.verify()
        _, current = await self._request("POST", "/resolve", {"target": slot["target"]})
        if current.get("state") == "unavailable":
            raise LibraryError(404, "source_unavailable")
        if current.get("state") not in {"exact", "whole_source"}:
            raise LibraryError(503, "invalid_nexus_response")

    async def _slot(self, media: dict[str, Any]) -> dict[str, Any]:
        from jarvis.home_reads import source_slot

        ordinal = media["slot"]
        if type(ordinal) is not int or not 1 <= ordinal <= 32:
            raise LibraryError(404, "source_unavailable")
        async with self.db.connect() as connection:
            indexed = await source_slot(
                connection, self.scope, UUID(media["reply_id"]), ordinal
            )
        if not isinstance(indexed, dict):
            raise LibraryError(404, "source_unavailable")
        slot = cast(dict[str, Any], indexed)
        if not self._same_account(slot) or not slot.get("filing_media_ref"):
            raise LibraryError(404, "source_unavailable")
        return slot

    async def context(
        self, media: str | dict[str, Any] | None, original: str | None
    ) -> dict[str, Any]:
        if isinstance(media, dict):
            slot = await self._slot(media)
            await self._require_filing_source(slot)
            media = slot["filing_media_ref"]
        await self.verify()
        _, data = await self._request(
            "POST",
            "/filing-context",
            {"media_ref": media, "original_command_id": original},
        )
        try:
            return FilingContext.model_validate(data).model_dump(mode="json")
        except ValueError:
            raise LibraryError(503, "invalid_filing_context") from None

    async def import_status(
        self, ref: str, source_attempt_id: str | None
    ) -> ImportStatus:
        if not ref or "/" in ref or ref in {".", ".."}:
            raise LibraryError(422, "invalid_import_reference")
        await self.verify()
        _, data = await self._request(
            "GET",
            "/imports/" + quote(ref, safe=""),
            query={"source_attempt_id": source_attempt_id}
            if source_attempt_id
            else None,
        )
        try:
            placements, obligations = data.pop("placements"), data.pop("obligations")
            return ImportStatus.model_validate(
                {
                    **data,
                    "placements_json": canonical_json_bytes(placements).decode()
                    if placements is not None
                    else None,
                    "obligations_json": canonical_json_bytes(obligations).decode(),
                }
            )
        except (KeyError, ValueError, TypeError):
            raise LibraryError(503, "invalid_import_status") from None

    async def _envelope(
        self, identifier: UUID, operation: str, request: dict[str, Any]
    ) -> dict[str, Any]:
        args = dict(request)
        if operation == "place":
            source = args.pop("media")
            args["media_ref"] = (
                (await self._slot(cast(dict[str, Any], source)))["filing_media_ref"]
                if isinstance(source, dict)
                else source
            )
            args.setdefault("expected_removal_revision", None)
        elif operation == "import_file":
            submission = UUID(args.pop("submission_id"))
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
            args.update(
                attachment_id=str(submission),
                filename=record.filename,
                content_type=mime,
                size_bytes=record.size_bytes,
                sha256=record.sha256,
            )
        return {
            "command_id": str(identifier),
            "operation": operation,
            "arguments": args,
        }

    @asynccontextmanager
    async def _bytes(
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
                    if exc.kind in {
                        "too_large",
                        "explicit_export_required",
                        "source_changed",
                        "response_too_large",
                        "file_too_large",
                        "truncated_stream",
                        "download_too_large",
                        "export_required",
                    }:
                        raise LibraryError(422, "submission_bytes_changed") from None
                    raise LibraryError(503, "drive_original_unavailable") from None
                finally:
                    _count(spent.attempts)
            if (file.size, file.sha256, file.media_type) != (
                args["size_bytes"],
                args["sha256"],
                args["content_type"],
            ):
                raise LibraryError(422, "submission_bytes_changed")
            with file.path.open("rb") as stream:
                yield stream

    async def _put(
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
        _count()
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

    async def _wire_receipt(
        self,
        method: Literal["GET", "POST"],
        path: str,
        body: dict[str, Any] | None,
        envelope: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            _, receipt = await self._request(method, path, body)
        except LibraryError as exc:
            if exc.receipt is None or exc.receipt.get("state") != "refused":
                raise
            receipt = exc.receipt
        digest = hashlib.sha256(
            json.dumps(
                {
                    "operation": envelope["operation"],
                    "arguments": envelope["arguments"],
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode()
        ).hexdigest()
        if (
            receipt.get("command_id"),
            receipt.get("operation"),
            receipt.get("request_digest"),
        ) != (envelope["command_id"], envelope["operation"], digest):
            raise LibraryError(503, "invalid_nexus_receipt")
        try:
            facts = receipt["outcome"]
            args = envelope["arguments"]
            match receipt["state"]:
                case "committed":
                    checked = LibraryReceipt.model_validate(
                        {k: receipt[k] for k in LibraryReceipt.model_fields}
                    )
                    if checked.operation == "place":
                        if (
                            facts["media_ref"] != args["media_ref"]
                            or facts["library_id"] != args["library_id"]
                            or facts["result"]
                            not in (
                                {"inserted", "already_present"}
                                if args["included"]
                                else {"removed", "already_absent"}
                            )
                        ):
                            raise ValueError
                    elif checked.operation == "undo_filing":
                        if (
                            facts["result"] != "undone"
                            or facts["original_command_id"]
                            != args["original_command_id"]
                        ):
                            raise ValueError
                    elif (
                        facts["result"] != "accepted"
                        or facts["library_id"] != args["library_id"]
                    ):
                        raise ValueError
                    return checked.model_dump(mode="json")
                case "prepared":
                    if (
                        envelope["operation"] != "import_file"
                        or type(facts["generation"]) is not int
                        or facts["generation"] < 1
                        or facts["session_id"] != envelope["command_id"]
                        or any(facts[k] != v for k, v in args.items())
                    ):
                        raise ValueError
                    return receipt
                case "refused":
                    if (
                        type(facts["status"]) is not int
                        or facts["status"] not in {403, 404, 409, 422}
                        or not isinstance(facts["code"], str)
                        or not isinstance(facts["message"], str)
                    ):
                        raise ValueError
                    return {
                        k: receipt[k]
                        for k in ("command_id", "operation", "state", "request_digest")
                    } | {
                        "outcome": {
                            "code": facts["code"],
                            "message": facts["message"],
                            "status": facts["status"],
                        }
                    }
                case _:
                    raise ValueError
        except (KeyError, TypeError, ValueError):
            raise LibraryError(503, "invalid_nexus_receipt") from None

    async def _reconcile(
        self, envelope: dict[str, Any], source: dict[str, Any] | None
    ) -> dict[str, Any]:
        identifier = UUID(envelope["command_id"])
        path = "/commands/" + str(identifier)
        await self.verify()
        try:
            receipt = await self._wire_receipt("GET", path, None, envelope)
        except LibraryError as exc:
            if (exc.status, exc.code) != (404, "E_NOT_FOUND"):
                raise
        else:
            if receipt["state"] != "prepared":
                return receipt
            try:
                return await self._wire_receipt(
                    "POST",
                    path + "/confirm",
                    {"generation": receipt["outcome"]["generation"]},
                    envelope,
                )
            except LibraryError as exc:
                if exc.code not in {
                    "E_STORAGE_MISSING",
                    "E_UPLOAD_GENERATION_STALE",
                    "E_UPLOAD_CAPABILITY_EXPIRED",
                }:
                    raise
        if source is not None:
            await self._require_filing_source(await self._slot(source))
        if envelope["operation"] != "import_file":
            return await self._wire_receipt("POST", "/commands", envelope, envelope)
        args = envelope["arguments"]
        async with self._bytes(args, identifier) as original:
            prepared = await self._wire_receipt("POST", "/commands", envelope, envelope)
            if prepared["state"] != "prepared":
                return prepared
            generation = prepared["outcome"]["generation"]
            upload = prepared.get("upload")
            if (
                not isinstance(upload, dict)
                or cast(dict[str, Any], upload).get("generation") != generation
            ):
                raise LibraryError(503, "invalid_nexus_upload")
            await self._put(cast(dict[str, Any], upload), args, original)
        return await self._wire_receipt(
            "POST", path + "/confirm", {"generation": generation}, envelope
        )

    async def _command(
        self,
        identifier: UUID,
        origin: dict[str, Any],
        operation: str,
        request: dict[str, Any],
    ) -> dict[str, Any]:
        if identifier.version != 4:
            raise LibraryError(422, "invalid_command_id")
        if self.tier != "curate":
            raise LibraryError(403, "curation_grant_required")
        table = nexus_library_command
        target = table.c.id == identifier
        identity = {"operation": operation, "arguments": request}
        async with self.db.connect() as connection:
            row = (
                (await connection.execute(select(table).where(target)))
                .mappings()
                .one_or_none()
            )
        if row is None:
            envelope = await self._envelope(identifier, operation, request)
            inserted = False
            try:
                async with self.db.begin() as connection:
                    inserted = (
                        await connection.scalar(
                            insert(table)
                            .values(
                                id=identifier,
                                scope=self.scope,
                                account_id=UUID(self.account_id),
                                origin=origin,
                                request=identity,
                                envelope=envelope,
                            )
                            .on_conflict_do_nothing(index_elements=[table.c.id])
                            .returning(table.c.id)
                        )
                    ) is not None
                    row = (
                        (await connection.execute(select(table).where(target)))
                        .mappings()
                        .one()
                    )
            finally:
                if inserted and origin.get("kind") == "home":
                    # Run a durable-row check even if the browser vanishes during commit.
                    due = datetime.now(UTC) + timedelta(seconds=60)
                    self.home_retry_at = (
                        min(self.home_retry_at, due) if self.home_retry_at else due
                    )
                    self.notify_home_work()
        if (row["scope"], str(row["account_id"]), row["origin"], row["request"]) != (
            self.scope,
            self.account_id,
            origin,
            identity,
        ):
            raise LibraryError(409, "command_payload_changed")
        # Read current membership separately from this historical receipt.
        if row["receipt"] is not None:
            return row["receipt"]
        media = request.get("media")
        if media is None and origin.get("kind") == "home":
            media = {"reply_id": origin["reply_id"], "slot": origin["slot"]}
        source = cast(dict[str, Any], media) if isinstance(media, dict) else None
        try:
            receipt = await self._reconcile(row["envelope"], source)
        except LibraryError as exc:
            abort_reason = {
                "source_unavailable": "source_unavailable",
                "submission_unavailable": "attachment_unavailable",
                "submission_bytes_changed": "attachment_changed",
            }.get(exc.code)
            if abort_reason:
                envelope = row["envelope"]
                receipt = await self._wire_receipt(
                    "POST",
                    "/commands/" + str(identifier) + "/abort",
                    {
                        "operation": envelope["operation"],
                        "arguments": envelope["arguments"],
                        "reason": abort_reason,
                    },
                    envelope,
                )
            elif (
                exc.status not in {401, 403}
                and exc.receipt is None
                and exc.code.startswith("E_")
            ):
                # No receipt means the original command can still be in flight.
                raise LibraryError(503, exc.code) from None
            else:
                raise
        if receipt["state"] not in {"committed", "refused"}:
            raise LibraryError(503, "nexus_command_pending")
        async with self.db.begin() as connection:
            await connection.execute(
                update(table)
                .where(target, table.c.receipt.is_(None))
                .values(receipt=receipt)
            )
            recorded = await connection.scalar(select(table.c.receipt).where(target))
            if recorded != receipt:
                raise RuntimeError("nexus changed a settled command receipt")
        return receipt

    async def recover_home(self) -> int:
        """Resume previously entered Home gestures, including after the tab closes."""
        now = datetime.now(UTC)
        if self.home_retry_at is None or self.home_retry_at > now:
            return 0
        self.home_retry_at = None
        table = nexus_library_command
        async with self.db.connect() as connection:
            rows = (
                (
                    await connection.execute(
                        select(table)
                        .where(
                            table.c.scope == self.scope,
                            table.c.account_id == UUID(self.account_id),
                            table.c.origin["kind"].as_string() == "home",
                            table.c.receipt.is_(None),
                        )
                        .order_by(table.c.created_at, table.c.id)
                    )
                )
                .mappings()
                .all()
            )
        settled = 0
        for row in rows:
            try:
                await self._command(
                    row["id"],
                    row["origin"],
                    row["request"]["operation"],
                    row["request"]["arguments"],
                )
            except LibraryError:
                if self.home_retry_at is None:
                    self.home_retry_at = now + timedelta(seconds=60)
            else:
                settled += 1
        return settled

    @staticmethod
    def _current_receipt(
        receipt: dict[str, Any], context: dict[str, Any] | None
    ) -> dict[str, Any]:
        facts = receipt["outcome"]
        current = (
            next(
                (
                    d
                    for d in context["destinations"]
                    if d["library_id"] == facts.get("library_id")
                ),
                None,
            )
            if context
            else None
        )
        return {
            **receipt,
            "undo_eligible": bool(
                context
                and context["undo_eligible"] is True
                and facts.get("undoable_at_commit") is True
            ),
            "currently_included": current["included"] if current else None,
        }

    async def home_filing_context(
        self, reply: UUID, number: int, slot: dict[str, Any]
    ) -> dict[str, Any]:
        selector = {"reply_id": str(reply), "slot": number}
        if await self._slot(selector) != slot:
            raise LibraryError(404, "source_unavailable")
        table = nexus_library_command
        async with self.db.connect() as connection:
            rows = (
                await connection.execute(
                    select(table.c.id, table.c.receipt)
                    .where(
                        table.c.scope == self.scope,
                        table.c.account_id == UUID(self.account_id),
                        or_(
                            table.c.origin == {"kind": "home", **selector},
                            table.c.request["arguments"]["media"] == selector,
                        ),
                    )
                    .order_by(table.c.created_at.desc(), table.c.id.desc())
                )
            ).all()
        pending = next((str(row.id) for row in rows if row.receipt is None), None)
        recent = next((row.receipt for row in rows if row.receipt is not None), None)
        insertions = [
            str(row.id)
            for row in rows
            if row.receipt and row.receipt["outcome"].get("undoable_at_commit") is True
        ]
        first = next(iter(insertions), None)
        context = await self.filing_context(slot, first)
        undo = first if context["undo_eligible"] is True else None
        if not undo:
            for candidate in insertions[1:]:
                checked = await self.context(slot["filing_media_ref"], candidate)
                if checked["undo_eligible"] is True:
                    undo = candidate
                    break
        history = self._current_receipt(recent, context) if recent is not None else None
        if history is not None:
            history["undo_eligible"] = undo == history["command_id"]
        return {
            **context,
            "pending_command_id": pending,
            "recent_receipt": history,
            "undo_command_id": undo,
        }

    async def quick_filing(
        self, reply: UUID, slot: int, indexed: dict[str, Any], gesture: dict[str, Any]
    ) -> dict[str, Any]:
        selector = {"reply_id": str(reply), "slot": slot}
        if await self._slot(selector) != indexed:
            raise LibraryError(404, "source_unavailable")
        origin = {"kind": "home", **selector}
        args = dict(gesture)
        identifier = UUID(args.pop("command_id"))
        operation = args.pop("operation")
        if operation == "place":
            args["media"] = selector
        elif operation == "undo_filing":
            original_id = UUID(args["original_command_id"])
            async with self.db.connect() as connection:
                original = await connection.scalar(
                    select(nexus_library_command.c.receipt).where(
                        nexus_library_command.c.id == original_id,
                        nexus_library_command.c.scope == self.scope,
                        nexus_library_command.c.account_id == UUID(self.account_id),
                    )
                )
            if (
                not original
                or original.get("operation") != "place"
                or original["outcome"].get("media_ref") != indexed["filing_media_ref"]
            ):
                raise LibraryError(409, "original_filing_unavailable")
        else:
            raise LibraryError(422, "invalid_filing_gesture")
        receipt = await self._command(identifier, origin, operation, args)
        if receipt["state"] == "refused":
            raise LibraryError(409, receipt["outcome"]["code"], receipt=receipt)
        try:
            context = await self.filing_context(
                slot=indexed,
                original_command_id=str(identifier)
                if receipt["outcome"].get("undoable_at_commit")
                else None,
            )
        except LibraryError:
            context = None
        return self._current_receipt(receipt, context)

    async def mutate(
        self, identifier: UUID, tool_id: ToolId, arguments: BaseModel
    ) -> tuple[ToolResult, int]:
        encoded = arguments.model_dump(mode="json")
        async with self.db.begin() as connection:
            stored = await local_mutation(
                connection, self.scope, identifier, tool_id, encoded
            )
            if not isinstance(stored, StoredAction):
                return stored, 0
        args = dict(encoded)
        if tool_id == "nexus.import":
            if args["submission_id"] is not None:
                operation = "import_file"
                del args["url"]
            else:
                operation = "import_url"
                del args["submission_id"]
        else:
            operation = "place" if tool_id == "nexus.library.place" else "undo_filing"
        if operation == "place":
            ref, source = args.pop("media_ref"), args.pop("source")
            args["media"] = ref if ref is not None else source
        with library_attempts() as count:
            try:
                receipt = await self._command(
                    identifier,
                    {"kind": "action", "request_id": str(stored.origin_message_id)},
                    operation,
                    args,
                )
                if receipt["state"] == "refused":
                    raise LibraryError(
                        receipt["outcome"]["status"],
                        receipt["outcome"]["code"],
                        receipt=receipt,
                    )
                result: ToolResult = {"type": "Success", "value": receipt}
            except LibraryError as exc:
                if exc.receipt is None and (
                    exc.status >= 500 or exc.status in {401, 403}
                ):
                    raise LibraryPending(exc.code) from None
                result = {
                    "type": "Failure",
                    "error": LibraryFailure(
                        status=exc.status, code=exc.code
                    ).model_dump(mode="json"),
                }
        async with self.db.begin() as connection:
            checked = await local_mutation(
                connection, self.scope, identifier, tool_id, encoded
            )
            if not isinstance(checked, StoredAction):
                return checked, count[0]
            await complete_local_action(connection, checked, result, datetime.now(UTC))
        return result, count[0]
