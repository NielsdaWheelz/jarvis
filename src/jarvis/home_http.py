"""Private, same-origin browser interface to the canonical assistant."""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable
from datetime import date as CivilDate
from hashlib import sha256
from json import JSONDecodeError
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol, cast
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from llm_tools import canonical_json_bytes
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncConnection
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint

from jarvis._stream import read_body
from jarvis.antigravity_personal import PermissionChoiceConflict, Permissions
from jarvis.attachments import AttachmentStore, SpoolFull, WebUpload
from jarvis.citation_sources import MAX_SOURCES, read_source, source_is_available
from jarvis.connectors import GoogleCredentialDefect
from jarvis.db import agy_chat_turn, message
from jarvis.home_drive import DriveReader, mount_drive
from jarvis.home_gmail import mount_gmail_files
from jarvis.home_pages import (
    HOME_ORIGIN,
    PAGE_CSP,
    REV_PATTERN,
    SLUG_PATTERN,
    HomePages,
)
from jarvis.home_reads import (
    artifact_discussion,
    clear_shown,
    conversation_attention,
    conversation_page,
    mail_revision,
    record_shown,
    shown_totals,
    source_slot,
    todo_results,
    visible_messages,
)
from jarvis.home_uploads import attachment_response, read_submission
from jarvis.mail_editor import MailEditor
from jarvis.mail_editor_http import build_mail_editor_router
from jarvis.messages import (
    IngressUnavailable,
    InvalidReference,
    OwnerControl,
    SubmissionConflict,
)
from jarvis.nexus_library import LibraryError, LibraryStore
from jarvis.ownership import Database, DeploymentOwnershipDefect
from jarvis.phone import (
    CanonicalUUID,
    Enrollment,
    InactivePhone,
    PhoneSlot,
    StalePhone,
    canonical_uuid,
)
from jarvis.presence import Presence
from jarvis.work import WorkRequestError, WorkStore
from jarvis.workspace_consent import WorkspaceApprovals
from jarvis.workspace_enrollment import WorkspaceEnrollment
from jarvis.workspace_reads import WorkspaceReads

_STATIC = Path(__file__).parent / "static" / "home"
_PHONE_ROUTE = "/api/push/phone"
_SHELL_CSP = (
    "default-src 'self'; object-src 'none'; base-uri 'none'; "
    "frame-ancestors 'none'; form-action 'self'; img-src 'self' blob:"
)


class Submit(Protocol):
    async def __call__(
        self,
        submission_id: UUID,
        text: str,
        ref: object,
        uploads: tuple[WebUpload, ...],
        *,
        control: OwnerControl | None = None,
    ) -> tuple[UUID, bool]: ...


class _MessageIds(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    ids: list[CanonicalUUID] = Field(min_length=1, max_length=200)


class _ShownClear(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    through: CanonicalUUID


class _WorkGesture(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    command_id: CanonicalUUID
    operation: Literal["complete", "reopen", "set_check", "undo"]
    date: CivilDate | None = None
    checked: bool | None = None
    original_command_id: CanonicalUUID | None = None


class _FilingGuards(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    included: bool
    expected_order_revision: Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")]
    expected_removal_revision: (
        Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")] | None
    ) = None


class _FilingGesture(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    command_id: CanonicalUUID
    operation: Literal["place", "undo_filing"]
    library_id: CanonicalUUID | None = None
    guards: _FilingGuards | None = None
    original_command_id: CanonicalUUID | None = None


class _NativePermissionChoice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    option_id: str


class _WorkspaceChoice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    choice: str | None = Field(max_length=256)


def create_home_app(
    *,
    database: Database,
    scope: str,
    owner_timezone: str,
    work: WorkStore,
    attachments: AttachmentStore,
    submit: Submit,
    pages: Path,
    phone: PhoneSlot,
    presence: Presence,
    drive_reader: DriveReader | None = None,
    mail_editor: MailEditor | None = None,
    source_enrollment: Callable[[], WorkspaceEnrollment | None] | None = None,
    gmail_reads: WorkspaceReads | None = None,
    observe_chat: Callable[[], Awaitable[None]] | None = None,
    permissions: Permissions | None = None,
    workspace_approvals: WorkspaceApprovals | None = None,
    library: LibraryStore | None = None,
) -> FastAPI:
    app = FastAPI(
        docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False
    )
    catalog = HomePages(pages)
    editor_epoch = mail_editor.epoch if mail_editor is not None else None
    library_account = library.account_id if library is not None else None

    async def private(request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path.startswith("/api/mail/") and (
            "authorization" in request.headers
            or request.headers.get("sec-fetch-site") != "same-origin"
        ):
            response = JSONResponse({"detail": "browser session required"}, 403)
        elif (
            request.method not in {"GET", "HEAD"}
            and request.headers.get("origin") != HOME_ORIGIN
        ):
            response = JSONResponse({"detail": "invalid origin"}, status_code=400)
        elif (
            (
                request.url.path.startswith("/api/")
                and request.method not in {"GET", "HEAD"}
            )
            or request.url.path
            in {
                "/api/messages",
                "/api/workspace/approvals",
                "/api/home",
                "/api/artifacts",
                "/api/shown",
                "/api/shown/clear",
            }
            or request.url.path.startswith(
                ("/api/messages/", "/api/submissions/", "/api/artifacts/")
            )
        ) and request.headers.getlist("x-jarvis-viewer-contract") != ["one-main-v3"]:
            response = JSONResponse(
                {"detail": "reload the jarvis viewer or update the android app"},
                status_code=426,
            )
        else:
            try:
                response = await call_next(request)
            except (
                OSError,
                JSONDecodeError,
                OperationalError,
                DeploymentOwnershipDefect,
            ) as exc:
                logging.getLogger(__name__).warning(
                    "home request unavailable: %s", type(exc).__name__
                )
                response = JSONResponse({"detail": "unavailable"}, status_code=503)
        cache_control = "private, no-store"
        if response.status_code in (200, 206, 304) and re.fullmatch(
            r"/static/home/fonts/[^/]+-[a-f0-9]{8}\.woff2", request.url.path
        ):
            cache_control = "private, max-age=31536000, immutable"
        elif request.url.path == _PHONE_ROUTE or "no-transform" in response.headers.get(
            "Cache-Control", ""
        ):
            # Preserve the phone tag and the exact byte count on private streams.
            cache_control += ", no-transform"
        response.headers["Cache-Control"] = cache_control
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    async def put(
        submission_id: UUID, request: Request, response: Response
    ) -> dict[str, Any]:
        try:
            async with read_submission(request, submission_id) as (
                body,
                raw_ref,
                uploads,
                control,
            ):
                identifier, created = await submit(
                    submission_id, body, raw_ref, uploads, control=control
                )
        except IngressUnavailable as exc:
            raise HTTPException(503, "jarvis is offline") from exc
        except SpoolFull as exc:
            raise HTTPException(413, "unfiled upload space is full") from exc
        except SubmissionConflict as exc:
            raise HTTPException(409, "submission id was already used") from exc
        except InvalidReference as exc:
            raise HTTPException(422, "invalid reference") from exc
        except WorkRequestError as exc:
            raise HTTPException(exc.status, exc.code) from None
        response.status_code = 201 if created else 200
        async with database.connect() as conn:
            return await receipt(conn, identifier)

    async def submission(submission_id: UUID) -> dict[str, Any]:
        async with database.connect() as conn:
            identifier = await conn.scalar(
                select(message.c.id).where(
                    message.c.source_conversation_id == scope,
                    message.c.role == "owner",
                    message.c.source == "web",
                    message.c.source_message_id == str(submission_id),
                )
            )
            if identifier is None:
                raise HTTPException(404)
            result = await receipt(conn, identifier)
        result["permission"] = (
            None if permissions is None else permissions.view(str(submission_id))
        )
        return result

    async def choose_native_permission(
        submission_id: UUID,
        permission_id: str,
        body: _NativePermissionChoice,
    ) -> dict[str, str]:
        try:
            if permissions is None:
                raise PermissionChoiceConflict("permission stream is closed")
            await permissions.answer(str(submission_id), permission_id, body.option_id)
        except PermissionChoiceConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"option_id": body.option_id}

    async def choose_workspace_approval(
        identifier: UUID, body: _WorkspaceChoice
    ) -> Response:
        if workspace_approvals is None:
            return Response(status_code=409)
        accepted = await workspace_approvals.respond(identifier, body.choice)
        return Response(status_code=204 if accepted else 409)

    async def workspace_approval(invocation_id: UUID) -> dict[str, object] | None:
        if workspace_approvals is None:
            return None
        items = await workspace_approvals.pending(invocation_id)
        return items[0] if items else None

    async def workspace_approval_file(identifier: UUID) -> Response:
        content = (
            None
            if workspace_approvals is None
            else await workspace_approvals.file(identifier)
        )
        if content is None:
            raise HTTPException(404, "workspace file unavailable")
        return Response(
            content,
            media_type="application/octet-stream",
            headers={"Content-Disposition": "attachment", "Cache-Control": "no-store"},
        )

    async def read_presence(request: Request) -> Response:
        if request.query_params:
            raise HTTPException(422, "presence takes no query")
        as_of, state = await presence.read()
        tag = '"' + sha256(canonical_json_bytes(state)).hexdigest() + '"'
        headers = {"ETag": tag}
        if any(
            value.strip().removeprefix("W/") in {tag, "*"}
            for field in request.headers.getlist("If-None-Match")
            for value in field.split(",")
        ):
            return Response(status_code=304, headers=headers)
        return JSONResponse({"as_of": as_of, **state}, headers=headers)

    async def source_grant() -> WorkspaceEnrollment | None:
        if source_enrollment is None:
            return None
        try:
            return await run_in_threadpool(source_enrollment)
        except (OSError, GoogleCredentialDefect):
            logging.getLogger(__name__).debug("source enrollment unavailable")
            return None

    async def history(before: str | None = None) -> dict[str, Any]:
        if before is None and observe_chat is not None:
            await observe_chat()
        try:
            grant = await source_grant()
            async with database.connect() as conn:
                await conn.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                )
                items, next_before = await conversation_page(
                    conn,
                    scope,
                    before,
                    editor_epoch=editor_epoch,
                    source_grant=grant,
                    library_account=library_account,
                )
                attention = await conversation_attention(
                    conn, scope, [item["id"] for item in items]
                )
                result = {"items": items, "next_before": next_before, **attention}
        except ValueError as exc:
            raise HTTPException(422, "invalid cursor") from exc
        if before is None:
            async with database.connect() as conn:
                result["agy_queued"] = (
                    await conn.scalar(
                        select(agy_chat_turn.c.app_turn_id)
                        .where(
                            agy_chat_turn.c.conversation_id == scope,
                            agy_chat_turn.c.state == "queued",
                        )
                        .limit(1)
                    )
                ) is not None
            result["visible_message_projection"] = True
            result["workspace_approvals"] = (
                await workspace_approvals.pending() if workspace_approvals else []
            )
        result["permission"] = None if permissions is None else permissions.view()
        return result

    async def receipt(conn: AsyncConnection, identifier: UUID) -> dict[str, Any]:
        (row,) = await visible_messages(
            conn,
            scope,
            [identifier],
            editor_epoch=editor_epoch,
            library_account=library_account,
        )
        if row is None:
            raise HTTPException(503, "message unavailable")
        return {"id": identifier, "message": row}

    async def shown() -> dict[str, int]:
        async with database.connect() as conn:
            return await shown_totals(conn, scope)

    async def report_shown(body: _MessageIds) -> Response:
        async with database.begin() as conn:
            await record_shown(conn, scope, body.ids)
        return Response(status_code=204)

    async def clear(body: _ShownClear) -> Response:
        async with database.begin() as conn:
            if not await clear_shown(conn, scope, body.through):
                raise HTTPException(422, "clear requires a tracked message")
        return Response(status_code=204)

    async def message_projection(body: _MessageIds) -> list[dict[str, Any] | None]:
        grant = await source_grant()
        async with database.connect() as conn:
            await conn.execute(
                text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            )
            return await visible_messages(
                conn,
                scope,
                body.ids,
                editor_epoch=editor_epoch,
                source_grant=grant,
                library_account=library_account,
            )

    async def one_message(identifier: UUID) -> dict[str, Any]:
        grant = await source_grant()
        async with database.connect() as conn:
            (row,) = await visible_messages(
                conn,
                scope,
                [identifier],
                editor_epoch=editor_epoch,
                source_grant=grant,
                library_account=library_account,
            )
        if row is None:
            raise HTTPException(404)
        return row

    async def cited_source(
        identifier: str, slot: str
    ) -> tuple[UUID, int, dict[str, Any]]:
        try:
            reply = canonical_uuid(identifier)
        except ValueError as exc:
            raise HTTPException(404) from exc
        if not re.fullmatch(r"[1-9][0-9]?", slot) or int(slot) > MAX_SOURCES:
            raise HTTPException(404)
        async with database.connect() as conn:
            locator = await source_slot(conn, scope, reply, int(slot))
        if locator is None:
            raise HTTPException(404)
        return (
            reply,
            int(slot),
            cast(dict[str, Any], locator) if isinstance(locator, dict) else {},
        )

    async def evidence(identifier: str, slot: str) -> dict[str, Any]:
        _, _, indexed = await cited_source(identifier, slot)
        if indexed.get("kind") == "nexus":
            if library is None:
                return {"kind": "nexus", "state": "unavailable"}
            return await library.resolve(indexed)
        grant = await source_grant()
        async with database.connect() as conn:
            if not source_is_available(indexed, grant):
                reason = (
                    "grant_fenced" if indexed.get("state") == "available" else "unbound"
                )
                logging.getLogger(__name__).debug("source unavailable: %s", reason)
                return {"state": "unavailable"}
            detail = await read_source(conn, scope, indexed, grant)
        if detail["state"] != "available":
            logging.getLogger(__name__).debug("source unavailable: receipt_unavailable")
        elif not source_is_available(indexed, await source_grant()):
            logging.getLogger(__name__).debug("source unavailable: grant_changed")
            return {"state": "unavailable"}
        return detail

    async def filing(identifier: str, slot: str, request: Request) -> dict[str, Any]:
        reply, number, indexed = await cited_source(identifier, slot)
        if indexed.get("kind") != "nexus":
            raise HTTPException(404)
        if library is None:
            raise HTTPException(503, "nexus_library_unavailable")
        try:
            if request.method == "GET":
                return await library.home_filing_context(reply, number, indexed)
            invalid = HTTPException(422, "invalid_filing_gesture")
            body = await read_body(request.stream(), 2048, invalid)
            try:
                gesture = _FilingGesture.model_validate_json(body)
            except ValidationError:
                raise invalid from None
            supplied = gesture.model_fields_set - {"command_id", "operation"}
            arguments = gesture.model_dump(mode="json", exclude_unset=True)
            if gesture.operation == "place":
                guards = gesture.guards
                if (
                    supplied != {"library_id", "guards"}
                    or gesture.library_id is None
                    or guards is None
                    or (guards.expected_removal_revision is not None) != guards.included
                    or ("expected_removal_revision" in guards.model_fields_set)
                    != guards.included
                ):
                    raise invalid
                del arguments["guards"]
                arguments.update(guards.model_dump(exclude_unset=True))
            elif (
                supplied != {"original_command_id"}
                or gesture.original_command_id is None
            ):
                raise invalid
            return await library.quick_filing(reply, number, indexed, arguments)
        except LibraryError as exc:
            if exc.status in (401, 403):
                if request.method == "GET":
                    raise HTTPException(404, exc.code) from None
                raise HTTPException(503, "nexus_library_access_changed") from None
            raise HTTPException(exc.status, exc.code) from None

    async def revision(message_id: UUID, action_id: UUID) -> dict[str, Any]:
        async with database.connect() as conn:
            row = await mail_revision(
                conn, scope, message_id, action_id, editor_epoch=editor_epoch
            )
        if row is None:
            raise HTTPException(404)
        return row

    if mail_editor is not None:
        app.include_router(build_mail_editor_router(mail_editor, database, scope))

    async def todo_list(request: Request) -> dict[str, Any]:
        if request.query_params.multi_items() != [("all", "true")]:
            raise HTTPException(422, "expected only all=true")
        try:
            return await work.web_list()
        except WorkRequestError as exc:
            raise HTTPException(exc.status, exc.code) from None

    async def todo(identifier: UUID) -> dict[str, Any]:
        try:
            result = await work.get(identifier)
        except WorkRequestError as exc:
            raise HTTPException(exc.status, exc.code) from None
        return result.model_dump(mode="json")

    async def work_gesture(identifier: UUID, request: Request) -> dict[str, object]:
        body = await read_body(
            request.stream(), 2048, HTTPException(422, "invalid_work_gesture")
        )
        try:
            gesture = _WorkGesture.model_validate_json(body)
        except ValidationError:
            raise HTTPException(422, "invalid_work_gesture") from None
        required = {
            "complete": ("date",),
            "reopen": (),
            "set_check": ("date", "checked"),
            "undo": ("original_command_id",),
        }[gesture.operation]
        supplied = gesture.model_fields_set - {"command_id", "operation"}
        if supplied != set(required) or any(
            getattr(gesture, field) is None for field in required
        ):
            raise HTTPException(422, "invalid_work_gesture")
        try:
            return await work.quick(
                gesture.command_id,
                gesture.operation,
                identifier,
                day=gesture.date,
                checked=gesture.checked,
                original_command_id=gesture.original_command_id,
            )
        except WorkRequestError as exc:
            raise HTTPException(exc.status, exc.code) from None

    async def results(identifier: UUID, before: str | None = None) -> dict[str, Any]:
        async with database.connect() as conn:
            try:
                page = await todo_results(conn, scope, identifier, before)
            except ValueError as exc:
                raise HTTPException(422, "invalid cursor") from exc
        if page is None:
            try:
                available = await work.item_available(identifier)
            except WorkRequestError as exc:
                raise HTTPException(exc.status, exc.code) from None
            if not available:
                raise HTTPException(404)
            return {"items": [], "next_before": None}
        return page

    async def phone_registration(request: Request) -> JSONResponse:
        if request.method == "GET":
            state = await phone.read()
            return JSONResponse(state.public(), headers={"ETag": state.etag})

        tags = request.headers.getlist("If-Match")
        if not tags:
            raise HTTPException(428, "phone generation required")
        tag = tags[0]
        try:
            if len(tags) != 1 or len(tag) != 38 or tag[0] != '"' or tag[-1] != '"':
                raise ValueError()
            generation = canonical_uuid(tag[1:-1])
        except ValueError:
            raise HTTPException(422, "invalid phone generation") from None

        body = await read_body(
            request.stream(), 25 * 1024, HTTPException(422, "invalid enrollment body")
        )
        try:
            enrollment = Enrollment.model_validate_json(body)
        except ValidationError:
            raise HTTPException(422, "invalid enrollment") from None

        try:
            state = await phone.enroll(generation, enrollment)
        except StalePhone:
            raise HTTPException(412, "phone generation changed") from None
        except InactivePhone:
            raise HTTPException(409, "this phone is not active") from None
        return JSONResponse(state.public(), headers={"ETag": state.etag})

    async def file(identifier: UUID, request: Request) -> Response:
        return await attachment_response(
            attachments, identifier, head=request.method == "HEAD"
        )

    async def home() -> dict[str, dict[str, str] | None]:
        snapshot = await run_in_threadpool(catalog.snapshot)
        return {"view": snapshot.home()}

    def artifacts() -> dict[str, Any]:
        return {"items": catalog.snapshot().listing(), "timezone": owner_timezone}

    def artifact(slug: str) -> dict[str, Any]:
        item = catalog.snapshot().work(slug)
        if item is None:
            raise HTTPException(404)
        return {**item, "timezone": owner_timezone}

    async def discussion(slug: str, rev: str) -> dict[str, UUID | None]:
        snapshot = await run_in_threadpool(catalog.snapshot)
        ref = snapshot.view(slug, rev)
        if ref is None:
            raise HTTPException(404)
        async with database.connect() as conn:
            return {"message_id": await artifact_discussion(conn, scope, ref)}

    async def content(slug: str, rev: str) -> Response:
        body = await run_in_threadpool(catalog.content, slug, rev)
        if body is None:
            raise HTTPException(404)
        return Response(
            body, media_type="text/html", headers={"Content-Security-Policy": PAGE_CSP}
        )

    app.mount("/static/home", StaticFiles(directory=_STATIC), name="home-assets")

    async def shell() -> FileResponse:
        return FileResponse(
            _STATIC / "index.html", headers={"Content-Security-Policy": _SHELL_CSP}
        )

    async def artifact_shell(slug: str, request: Request) -> FileResponse:
        rev = request.path_params.get("rev")
        if (
            len(slug) > 64
            or not re.fullmatch(SLUG_PATTERN, slug)
            or (rev is not None and not re.fullmatch(REV_PATTERN, rev))
        ):
            raise HTTPException(404)
        return await shell()

    app.middleware("http")(private)
    app.add_api_route("/api/messages/{submission_id}", put, methods=["PUT"])
    app.add_api_route("/api/submissions/{submission_id}", submission, methods=["GET"])
    app.add_api_route(
        "/api/submissions/{submission_id}/permissions/{permission_id}",
        choose_native_permission,
        methods=["POST"],
    )
    app.add_api_route("/api/messages", history, methods=["GET"])
    app.add_api_route("/api/workspace/approvals", workspace_approval, methods=["GET"])
    app.add_api_route(
        "/api/workspace/approvals/{identifier}/file",
        workspace_approval_file,
        methods=["GET"],
    )
    app.add_api_route(
        "/api/workspace/approvals/{identifier}",
        choose_workspace_approval,
        methods=["POST"],
    )
    app.add_api_route("/api/messages/{identifier}", one_message, methods=["GET"])
    app.add_api_route("/api/messages/visible", message_projection, methods=["POST"])
    app.add_api_route("/api/shown", shown, methods=["GET"])
    app.add_api_route("/api/shown", report_shown, methods=["POST"], status_code=204)
    app.add_api_route("/api/shown/clear", clear, methods=["POST"], status_code=204)
    app.add_api_route("/api/presence", read_presence, methods=["GET"])
    app.add_api_route(
        "/api/messages/{identifier}/sources/{slot}", evidence, methods=["GET"]
    )
    app.add_api_route(
        "/api/messages/{identifier}/sources/{slot}/filing",
        filing,
        methods=["GET", "POST"],
    )
    app.add_api_route(
        "/api/mail/{message_id}/revision/{action_id}", revision, methods=["GET"]
    )
    app.add_api_route("/api/todos", todo_list, methods=["GET"])
    app.add_api_route("/api/todos/{identifier}", todo, methods=["GET"])
    app.add_api_route("/api/todos/{identifier}/results", results, methods=["GET"])
    app.add_api_route(
        "/api/todos/{identifier}/commands", work_gesture, methods=["POST"]
    )
    app.add_api_route(
        "/api/drive/origin/{identifier}/content", file, methods=["GET", "HEAD"]
    )
    mount_drive(app, drive_reader, attachments.pending, attachments.inspect)
    mount_gmail_files(app, gmail_reads, attachments, source_grant)
    app.add_api_route("/api/home", home, methods=["GET"])
    app.add_api_route(_PHONE_ROUTE, phone_registration, methods=["GET", "PUT"])
    app.add_api_route("/api/artifacts", artifacts, methods=["GET"])
    app.add_api_route("/api/artifacts/{slug}", artifact, methods=["GET"])
    app.add_api_route(
        "/api/artifacts/{slug}/{rev}/discussion", discussion, methods=["GET"]
    )
    app.add_api_route("/content/{slug}/{rev}", content, methods=["GET"])
    app.add_api_route("/mail/{message_id}/revision/{action_id}", shell, methods=["GET"])
    app.add_api_route(
        "/mail/{message_id}/draft/{create_action_id}", shell, methods=["GET"]
    )
    app.add_api_route("/", shell, methods=["GET"])
    app.add_api_route("/t/{identifier}", shell, methods=["GET"])
    app.add_api_route("/m/{identifier}", shell, methods=["GET"])
    app.add_api_route("/m/{identifier}/source/{slot}", shell, methods=["GET"])
    app.add_api_route("/m/{identifier}/table/{lines}/{digest}", shell, methods=["GET"])
    app.add_api_route("/f/{identifier}", shell, methods=["GET"])
    app.add_api_route("/files", shell, methods=["GET"])
    app.add_api_route("/files/{subject}/{identifier}", shell, methods=["GET"])
    app.add_api_route("/todos", shell, methods=["GET"])
    app.add_api_route("/artifacts", shell, methods=["GET"])
    app.add_api_route("/artifacts/{slug}", artifact_shell, methods=["GET"])
    app.add_api_route("/artifacts/{slug}/{rev}", artifact_shell, methods=["GET"])
    return app
