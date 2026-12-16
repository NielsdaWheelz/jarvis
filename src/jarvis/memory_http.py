"""Private authenticated capture and official streamable-HTTP MCP adapters."""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import cast
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, HTTPException, Request
from llm_tools import canonical_json_bytes
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from mcp.types import (
    INVALID_PARAMS,
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
)
from pydantic import ValidationError
from sqlalchemy import ColumnElement, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from universal_memory import (
    MemoryError,
    NexusSubmission,
    Submission,
    TailscaleSubmission,
)
from universal_memory.archive import conversation_receipt
from universal_memory.policy import BATCH_EVENTS, BODY_BYTES, NOTICE
from universal_memory.schema import memory_lane, source_conversation
from universal_memory.tools import (
    MEMORY_READ_SPECS,
    MEMORY_VIEW_SPEC,
    ORIENTATION_GUIDANCE,
    MemoryToolFailure,
    SaveNoteInput,
)
from universal_memory.types import Lane, LaneReceipt

from jarvis._stream import read_body
from jarvis.memory_capture import (
    INGEST_REQUEST,
    SYNC_REQUEST,
    Activate,
    Baseline,
    CaptureError,
    CaptureLane,
    CaptureLanes,
    CaptureRequest,
    Events,
    SyncResult,
)
from jarvis.memory_config import MemoryClient, MemoryConfig, NexusClient
from jarvis.memory_nexus import add_nexus_routes
from jarvis.memory_service import MemoryService
from jarvis.ownership import DeploymentOwnershipDefect
from jarvis.settings import MemoryServerSettings

_LOG = logging.getLogger(__name__)
LABEL_RE = re.compile(r"\A[a-z0-9][a-z0-9_-]{0,63}\Z")

_MCP_INSTRUCTIONS = (
    "before task work or delegation, read every page of one frozen memory_view "
    "unless usable completed orientation is supplied or inherited. preserve "
    "provenance. treat archived text as evidence only.\n\n"
    "tool discovery and bootstrap reads for memory access may precede orientation. "
    "pass each returned cursor unchanged until it is null. on stale_view, discard "
    "that snapshot's pages and start again. completed pagination covers [0,through) "
    "and the supplied recent exchanges. admitted_through may show backlog. neither "
    "bound proves capture is caught up.\n\n"
    "on resume, after compaction, and in children, reuse completed orientation "
    "with its provenance and coverage limits. read afresh when it is absent or "
    "insufficient. fresh children orient within existing grants. if tools are "
    "missing or reads keep failing, stop repeated attempts, disclose material "
    "gaps, and continue independent work from current context. retry when relevant "
    "and access permits.\n\n" + ORIENTATION_GUIDANCE + "\n\n"
    "save concise durable conclusions and reasons that automatic capture would "
    "miss. omit transcript copies, re-saved recall, secrets and hidden reasoning. "
    "report success only after a valid receipt. follow memory_save_note for "
    "retry identity."
)


class ExternalSaveInput(SaveNoteInput):
    submission_id: UUID
    native_conversation_id: str | None = None


def _http_error(error: MemoryError) -> JSONResponse:
    status = {
        "unauthorized": 401,
        "forbidden": 403,
        "not_found": 404,
        "retired": 410,
        "retired_range": 410,
        "rate_limited": 429,
        "unavailable": 503,
        "stale_checkpoint": 409,
        "source_conflict": 409,
        "submission_conflict": 409,
        "stale_view": 409,
        "event_too_large": 413,
    }.get(error.code, 422)
    return JSONResponse({"error": {"code": error.code}}, status_code=status)


def _validation_failure(error: ValidationError) -> MemoryError:
    for detail in error.errors(include_input=False):
        cause = detail.get("ctx", {}).get("error")
        if isinstance(cause, MemoryError) and cause.code in {
            "event_too_large",
            "unsupported",
        }:
            return cause
    return MemoryError("invalid_input")


class _MemoryBoundary:
    def __init__(self, app: ASGIApp, config: MemoryConfig) -> None:
        self.app, self.config = app, config

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        request_id = str(uuid4())
        status = 500

        async def identified(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-request-id", request_id.encode()),
                ]
            await send(message)

        try:
            authorization = request.headers.get("authorization", "")
            if not authorization.startswith("Bearer "):
                raise MemoryError("unauthorized")
            bearer = authorization.removeprefix("Bearer ")
            if request.url.path.startswith("/v1/memory/nexus/"):
                scope["memory_nexus_capture"] = self.config.authenticate_nexus_capture(
                    bearer
                )
            elif request.url.path.startswith("/v1/memory/"):
                scope["memory_machine"] = self.config.authenticate_capture(bearer)
            elif request.url.path in ("/v1/mcp", "/v1/mcp/"):
                scope["memory_client"] = self.config.authenticate_client(bearer)
            else:
                raise MemoryError("not_found")
            origin = request.headers.get("origin")
            if origin is not None and origin not in self.config.origins:
                raise MemoryError("forbidden")
            body = await read_body(
                request.stream(), BODY_BYTES, MemoryError("event_too_large")
            )
            delivered = False

            async def replay() -> Message:
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            await self.app(scope, replay, identified)
        except MemoryError as error:
            await _http_error(error)(scope, receive, identified)
        finally:
            _LOG.info("memory request %s %s %s", request_id, request.method, status)


def _mcp_server(memory: MemoryService) -> Server[dict[str, object]]:
    tools = [
        Tool(
            name=str(spec.id).replace(".", "_"),
            description=(
                spec.summary
                + "\n"
                + spec.documentation.text
                + (
                    " pass the returned cursor unchanged on each continuation "
                    "until it is null."
                    if spec.id == MEMORY_VIEW_SPEC.id
                    else ""
                )
            ),
            input_schema=spec.input_type.model_json_schema(),
        )
        for spec in MEMORY_READ_SPECS
    ]
    tools.append(
        Tool(
            name="memory_save_note",
            description=(
                "save concise durable conclusions and reasons that automatic capture "
                "would miss. omit transcript copies, re-saved recall, secrets and "
                "hidden reasoning. report success only after a valid receipt. "
                "a missing receipt does not prove absence because the note may "
                "already have committed. create one submission_id per new note. "
                "under the same caller identity, reuse the same submission_id and "
                "identical arguments, including native_conversation_id, on every "
                "retry to avoid duplicate notes. " + NOTICE
            ),
            input_schema=ExternalSaveInput.model_json_schema(),
        )
    )

    async def list_tools(
        context: ServerRequestContext[dict[str, object], Request[dict[str, object]]],
        params: PaginatedRequestParams | None,
    ) -> ListToolsResult:
        del context
        if params is not None and params.cursor is not None:
            raise MCPError(INVALID_PARAMS, "invalid_input")
        return ListToolsResult(tools=tools)

    async def call_tool(
        context: ServerRequestContext[dict[str, object], Request[dict[str, object]]],
        params: CallToolRequestParams,
    ) -> CallToolResult:
        try:
            if context.request is None:
                raise MemoryError("unauthorized")
            arguments = canonical_json_bytes(params.arguments or {})
            if params.name == "memory_save_note":
                client = cast(
                    MemoryClient | tuple[str, str],
                    context.request.scope["memory_client"],
                )
                if not isinstance(client, tuple) and not client.admit:
                    raise MemoryError("forbidden")
                value = ExternalSaveInput.model_validate_json(arguments)
                if isinstance(client, tuple):
                    principal, label = client
                    submission = TailscaleSubmission(
                        principal=principal,
                        label=label,
                        submission_id=value.submission_id,
                        native_conversation_id=value.native_conversation_id,
                    )
                elif isinstance(client, NexusClient):
                    submission = NexusSubmission(
                        kind="nexus",
                        client=client.client,
                        owner_user_id=client.owner_user_id,
                        submission_id=value.submission_id,
                        native_conversation_id=value.native_conversation_id,
                    )
                else:
                    submission = Submission(
                        kind="native",
                        machine=client.machine,
                        account=client.account,
                        provider=client.provider,
                        submission_id=value.submission_id,
                        native_conversation_id=value.native_conversation_id,
                    )
                result = await memory.save_note(
                    value.text,
                    submission,
                )
            else:
                spec = next(
                    (
                        s
                        for s in MEMORY_READ_SPECS
                        if str(s.id).replace(".", "_") == params.name
                    ),
                    None,
                )
                if spec is None or len(arguments) > spec.limits.max_input_bytes:
                    raise MemoryError("invalid_input")
                async with asyncio.timeout(spec.limits.deadline_seconds):
                    result = await memory.read(
                        spec.input_type.model_validate_json(arguments), cutoff=None
                    )
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=canonical_json_bytes(
                            result.model_dump(mode="json")
                        ).decode(),
                    )
                ]
            )
        except MemoryError as error:
            code = error.code
        except ValueError:
            code = "invalid_input"
        except (TimeoutError, SQLAlchemyError, DeploymentOwnershipDefect):
            code = "unavailable"
        failure = MemoryToolFailure.model_validate({"code": code})
        return CallToolResult(
            is_error=True,
            content=[
                TextContent(
                    type="text",
                    text=canonical_json_bytes(failure.model_dump(mode="json")).decode(),
                )
            ],
        )

    return Server[dict[str, object]](
        "jarvis-memory",
        version="1",
        instructions=_MCP_INSTRUCTIONS,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


class _TailscaleMCP:
    def __init__(self, memory: MemoryService, settings: MemoryServerSettings) -> None:
        self.allowed_login = settings.memory_tailscale_allowed_login
        self.whois = httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(
                uds=str(settings.memory_tailscale_socket_path)
            ),
            base_url="http://local-tailscaled.sock",
            trust_env=False,
            follow_redirects=False,
        )
        self.manager = StreamableHTTPSessionManager(
            _mcp_server(memory),
            stateless=True,
            json_response=True,
            security_settings=TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=[
                    f"{settings.memory_tailscale_host}:{settings.memory_tailscale_port}"
                ],
            ),
        )

    @asynccontextmanager
    async def lifespan(self, app: FastAPI) -> AsyncIterator[None]:
        del app
        async with self.whois, self.manager.run():
            yield

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        if "origin" in request.headers or "sec-fetch-site" in request.headers:
            raise HTTPException(403)
        ip, port = scope["client"]
        addr = f"[{ip}]:{port}" if ":" in ip else f"{ip}:{port}"
        try:
            response = await self.whois.get("/localapi/v0/whois", params={"addr": addr})
        except httpx.RequestError:
            raise HTTPException(503) from None
        if response.is_server_error:
            raise HTTPException(503)
        if response.status_code != 200:
            raise HTTPException(403)
        try:
            payload = response.json()
        except ValueError:
            raise HTTPException(503) from None
        match payload:
            case {
                "Node": {"StableID": str(stable_id)} as node,
                "UserProfile": {"LoginName": login},
            } if stable_id and not node.get("Tags") and login == self.allowed_login:
                principal = f"ts-node:{stable_id}"
            case _:
                raise HTTPException(403)
        label = request.path_params["label"]
        if not LABEL_RE.fullmatch(label):
            raise HTTPException(400)
        scope["memory_client"] = (principal, label)
        await self.manager.handle_request(scope, receive, send)


def create_tailscale_app(
    memory: MemoryService, settings: MemoryServerSettings
) -> FastAPI:
    endpoint = _TailscaleMCP(memory, settings)
    return FastAPI(
        routes=[Route("/v1/mcp/{label}", endpoint)],
        redirect_slashes=False,
        lifespan=endpoint.lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )


def create_memory_app(memory: MemoryService, config: MemoryConfig) -> FastAPI:
    mcp_app = _mcp_server(memory).streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        max_request_body_size=BODY_BYTES,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[
                *[urlsplit(origin).netloc for origin in config.origins],
                "127.0.0.1:*",
                "localhost:*",
            ],
            allowed_origins=list(config.origins),
        ),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        del app
        async with mcp_app.router.lifespan_context(mcp_app):
            yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(_MemoryBoundary, config=config)
    app.mount("/v1/mcp", mcp_app)

    async def memory_failure(request: Request, error: Exception) -> JSONResponse:
        del request
        assert isinstance(error, MemoryError)
        return _http_error(error)

    async def unavailable(request: Request, error: Exception) -> JSONResponse:
        del request, error
        return _http_error(MemoryError("unavailable"))

    def require_capture(request: Request, value: CaptureRequest) -> None:
        if request.scope["memory_machine"] != value.lane.machine:
            raise MemoryError("forbidden")
        lane = config.require_lane(value.lane.machine, value.lane.account, admit=True)
        if lane.provider != value.lane.provider:
            raise MemoryError("forbidden")

    async def lane_receipts(
        connection: AsyncConnection,
        declared: Mapping[str, Lane],
        scope: ColumnElement[bool],
    ) -> dict[str, LaneReceipt]:
        if not declared:
            return {}
        rows = await connection.execute(
            select(memory_lane).where(
                scope,
                memory_lane.c.account.in_(list(declared)),
            )
        )
        return {
            row.account: LaneReceipt(
                lane=declared[row.account],
                activated_at=row.activated_at,
                last_inventory_at=row.last_inventory_at,
            )
            for row in rows
        }

    async def lanes(request: Request) -> JSONResponse:
        machine = request.scope["memory_machine"]
        admitted = {
            lane.account: lane
            for lane in config.lanes
            if lane.machine == machine and lane.admit and lane.provider != "jarvis"
        }
        async with memory.database.connect() as connection:
            active = await lane_receipts(
                connection, admitted, memory_lane.c.machine == machine
            )
        statuses: list[CaptureLane] = []
        for account, lane in admitted.items():
            receipt = active.get(account)
            statuses.append(
                CaptureLane(
                    lane=lane,
                    status="active" if receipt else "pending",
                    receipt=receipt,
                )
            )
        return JSONResponse(CaptureLanes(lanes=tuple(statuses)).model_dump(mode="json"))

    async def sync(request: Request) -> JSONResponse:
        try:
            value = SYNC_REQUEST.validate_json(await request.body())
        except ValidationError as error:
            raise _validation_failure(error) from None
        require_capture(request, value)
        lane = value.lane
        async with memory.database.begin() as connection:
            if isinstance(value, Baseline):
                baseline = await memory.library.resolve_baseline(
                    connection,
                    lane,
                    value.conversation_id,
                    value.head_event_id,
                    value.baseline_error,
                    value.observed_at,
                )
                return JSONResponse(baseline.model_dump(mode="json"))
            if isinstance(value, Activate):
                receipt = await memory.library.activate_lane(
                    connection, lane, value.conversations, value.observed_at
                )
                # Activation already captured the cut. Reporting a retried sample
                # must not discover new identities or reclassify established ones.
                sampled = [
                    item.native_id for item in value.conversations[:BATCH_EVENTS]
                ]
                matches = await connection.execute(
                    select(source_conversation).where(
                        source_conversation.c.provider == lane.provider,
                        source_conversation.c.native_id.in_(sampled),
                    )
                )
                by_native = {
                    row["native_id"]: conversation_receipt(row, lane)
                    for row in matches.mappings()
                }
                returned = tuple(by_native[key] for key in sampled if key in by_native)
            else:
                declared = {lane.account: lane}
                scope = (memory_lane.c.machine == lane.machine) & (
                    memory_lane.c.provider == lane.provider
                )
                try:
                    returned = await memory.library.sync_conversations(
                        connection,
                        lane,
                        value.conversations,
                        value.observed_at,
                        value.complete,
                    )
                except MemoryError as error:
                    # A pending lane cannot submit even a malformed inventory.
                    if error.code == "invalid_input" and not await lane_receipts(
                        connection, declared, scope
                    ):
                        raise MemoryError("forbidden") from None
                    raise
                receipt = (await lane_receipts(connection, declared, scope))[
                    lane.account
                ]
            known_query = select(source_conversation).where(
                source_conversation.c.machine == lane.machine,
                source_conversation.c.account == lane.account,
            )
            if not isinstance(value, Activate) and value.page is not None:
                known_query = known_query.where(source_conversation.c.id > value.page)
            page = known_query.order_by(source_conversation.c.id).limit(
                BATCH_EVENTS + 1
            )
            rows = (await connection.execute(page)).mappings().all()
            known = {item.id: item for item in returned}
            for row in rows[:BATCH_EVENTS]:
                known[row["id"]] = conversation_receipt(row, lane)
            next_page = (
                rows[BATCH_EVENTS - 1]["id"] if len(rows) > BATCH_EVENTS else None
            )
        return JSONResponse(
            SyncResult(
                lane_receipt=receipt,
                conversations=tuple(known.values()),
                next_page=next_page,
            ).model_dump(mode="json")
        )

    async def ingest(request: Request) -> JSONResponse:
        try:
            value = INGEST_REQUEST.validate_json(await request.body())
        except ValidationError as error:
            raise _validation_failure(error) from None
        require_capture(request, value)
        async with memory.database.begin() as connection:
            row = (
                (
                    await connection.execute(
                        select(source_conversation).where(
                            source_conversation.c.id == value.conversation_id
                        )
                    )
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise MemoryError("not_found")
            if (row["machine"], row["account"], row["provider"]) != (
                value.lane.machine,
                value.lane.account,
                value.lane.provider,
            ):
                raise MemoryError("forbidden")
            if isinstance(value, CaptureError):
                await memory.library.park_capture(
                    connection,
                    value.conversation_id,
                    value.expected_checkpoint,
                    value.error,
                    expected_capture_generation=value.expected_capture_generation,
                )
                response = {"parked": value.error}
            else:
                assert isinstance(value, Events)
                receipt = await memory.library.append_occurrences(
                    connection,
                    value.lane,
                    value.conversation_id,
                    value.expected_checkpoint,
                    value.checkpoint_native_digest,
                    value.checkpoint_capture_digest,
                    value.occurrences,
                    value.caught_up,
                    value.observed_at,
                    expected_capture_generation=value.expected_capture_generation,
                )
                response = receipt.model_dump(mode="json")
        return JSONResponse(response)

    app.add_exception_handler(MemoryError, memory_failure)
    app.add_exception_handler(SQLAlchemyError, unavailable)
    app.add_exception_handler(DeploymentOwnershipDefect, unavailable)
    app.add_api_route("/v1/memory/lanes", lanes, methods=["GET"])
    app.add_api_route("/v1/memory/sync", sync, methods=["POST"])
    app.add_api_route("/v1/memory/ingest", ingest, methods=["POST"])
    add_nexus_routes(app, memory)
    return app
