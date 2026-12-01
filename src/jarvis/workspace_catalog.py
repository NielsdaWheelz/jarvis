"""The enrolled Google MCP catalog and native calls on Jarvis's closed tool wire."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import TYPE_CHECKING, Annotated, Any, Literal, cast
from uuid import UUID

from llm_tools import (
    Available,
    DeclaredToolFailure,
    ExecutionContext,
    HandlerSuccess,
    PolicyEpoch,
    PromptDocument,
    ReplayPolicy,
    ToolBinding,
    ToolEffect,
    ToolFamily,
    ToolId,
    ToolLimits,
    ToolSpec,
    canonical_json_bytes,
)
from llm_tools.content import utf8_slice
from pydantic import Field

from jarvis._model import ClosedModel
from jarvis.action_requests import CanonicalUuid
from jarvis.config import decode_config_json
from jarvis.workspace_mcp import (
    Product,
    WorkspaceError,
    WorkspaceMcpClient,
    workspace_attempts,
)
from jarvis.workspace_permissions import require_agent_operation

if TYPE_CHECKING:
    from jarvis.workspace_reads import WorkspaceReadAccess

CATALOG_READ_IDS = (ToolId("workspace.tools"), ToolId("workspace.read"))
CATALOG_WRITE_ID = ToolId("workspace.write")
WIRE_BYTES = 2 * 1024 * 1024
CHUNK_BYTES = 24 * 1024
CATALOG_RPC_LIMIT = 12
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,95}$")]


class NativeCall(ClosedModel):
    product: Product
    name: Name
    arguments_json: str

    def arguments(self) -> dict[str, object]:
        try:
            obj = decode_config_json(self.arguments_json.encode())
            if not isinstance(obj, dict):
                raise ValueError
            canonical_json_bytes(obj)
            return cast(dict[str, object], obj)
        except (UnicodeError, ValueError, RecursionError):
            raise WorkspaceError("invalid_arguments", known_no_effect=True) from None


class _Window(ClosedModel):
    offset: Annotated[int, Field(ge=0)] = 0
    digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None


class CatalogLookup(_Window):
    product: Product
    name: Name | None = None


class CatalogRead(NativeCall, _Window):
    pass


class CatalogResult(ClosedModel):
    visibility: Literal["v1", "v1self", "google_self"] = "google_self"
    json_text: str
    total_bytes: int
    offset: int
    next_offset: int | None
    digest: str


class CatalogFailure(ClosedModel):
    type: Literal["WorkspaceCatalogFailure"] = "WorkspaceCatalogFailure"
    product: Product
    operation: str
    kind: str
    origin: str
    representation: str
    http_status: int | None
    rpc_code: int | None
    provider_reason: str | None
    approval_ref: CanonicalUuid | None = Field(
        default=None, exclude_if=lambda ref: ref is None
    )


# These two bindings retain the private message source and the owner draft editor.
_TYPED = {
    ("gmail", "get_message"): "gmail.get_message",
    ("gmail", "create_draft"): "gmail.create_draft",
}


def require_native_route(call: NativeCall) -> dict[str, object]:
    require_agent_operation(call.product, call.name)
    if (call.product, call.name) in _TYPED:
        raise WorkspaceError("use_typed_google_tool", known_no_effect=True)
    return call.arguments()


def _describe(
    product: Product, name: str | None, tools: dict[str, dict[str, object]]
) -> object:
    entries: list[dict[str, str]] = []
    for op, descriptor in sorted(tools.items()):
        if name is not None and name != op:
            continue
        annotations = cast(dict[str, object], descriptor["annotations"])
        effect = "read" if annotations["readOnlyHint"] else "write"
        callback = _TYPED.get((product, op), f"workspace.{effect}")
        if name is not None:
            return descriptor | {"jarvisCallback": callback}
        entries.append({"name": op, "effect": effect, "callback": callback})
    if name is not None:
        raise WorkspaceError("unsupported")
    return entries


def catalog_reads(
    client: WorkspaceMcpClient,
    grant_id: UUID | None,
    access: Callable[[], WorkspaceReadAccess],
) -> ToolFamily:
    def binding(
        name: str,
        input_type: type[CatalogRead] | type[CatalogLookup],
        summary: str,
    ) -> ToolBinding[Any, Any, Any]:
        spec = ToolSpec(
            id=ToolId(name),
            summary=summary,
            documentation=PromptDocument(
                summary + " Use the indicated Jarvis callback and its input contract. "
                "A named lookup includes Google's input and output schemas. "
                "Continue UTF-8 JSON with next_offset and digest. "
                "Visibility identifies the Google endpoint. Google can omit results."
            ),
            input_type=input_type,
            success_type=CatalogResult,
            error_type=CatalogFailure,
            effect=ToolEffect.Read,
            limits=ToolLimits(WIRE_BYTES, 256 * 1024, CATALOG_RPC_LIMIT, 60.0),
        )

        async def execute(
            value: CatalogRead | CatalogLookup, context: ExecutionContext
        ) -> HandlerSuccess[CatalogResult]:
            selectors = value.model_dump(mode="json")
            with workspace_attempts(
                context.grant.limits.max_attempts, seconds=50
            ) as meter:
                try:
                    if grant_id is None:
                        raise WorkspaceError("grant_unavailable")
                    bound = access()
                    if isinstance(value, CatalogLookup):
                        await bound.before_send(
                            name, selectors, value.product, "tools/list", {}
                        )
                        tools = await client.tools_for(value.product, grant_id=grant_id)
                        response = _describe(value.product, value.name, tools)
                    else:
                        args = require_native_route(value)

                        async def fence() -> None:
                            await bound.before_send(
                                name, selectors, value.product, value.name, args
                            )

                        response = await client.call_catalogued(
                            value.product,
                            value.name,
                            args,
                            grant_id=grant_id,
                            invocation_id=bound.invocation_id,
                            before_send=fence,
                            write=False,
                            max_response_bytes=WIRE_BYTES,
                        )
                    encoded = canonical_json_bytes(response)
                    digest = hashlib.sha256(encoded).hexdigest()
                    if (
                        value.offset or value.digest is not None
                    ) and value.digest != digest:
                        raise WorkspaceError("source_changed")
                    try:
                        part = utf8_slice(encoded, value.offset, CHUNK_BYTES)
                    except ValueError:
                        raise WorkspaceError("invalid_offset") from None
                    end = value.offset + len(part)
                    result = CatalogResult(
                        visibility=client.foreground_endpoint,
                        json_text=part.decode(),
                        total_bytes=len(encoded),
                        offset=value.offset,
                        next_offset=end if end < len(encoded) else None,
                        digest=digest,
                    )
                except WorkspaceError as exc:
                    raise DeclaredToolFailure(
                        CatalogFailure(
                            product=exc.request.product
                            if exc.request
                            else value.product,
                            operation=exc.request.operation
                            if exc.request
                            else (
                                value.name
                                if isinstance(value, CatalogRead)
                                else "tools/list"
                            ),
                            kind=exc.kind,
                            origin=exc.origin,
                            representation=exc.representation,
                            http_status=exc.http_status,
                            rpc_code=exc.rpc_code,
                            provider_reason=exc.provider_reason,
                            approval_ref=str(exc.approval_ref)
                            if exc.approval_ref is not None
                            else None,
                        ),
                        actual_attempts=meter.attempts,
                    ) from exc
            return HandlerSuccess(result, actual_attempts=meter.attempts)

        return ToolBinding(
            spec=spec,
            execute=Available(execute),
            replay_policy=ReplayPolicy.BilledOnce,
            implementation_revision="jarvis-google-catalog-read-v2",
            policy_epoch=PolicyEpoch("jarvis-google-catalog-read-v2"),
            policy_inputs={"authority": "host-bound-workspace-read"},
        )

    bindings = (
        binding(
            "workspace.tools",
            CatalogLookup,
            "List an enrolled Google service's tools or get a tool's full MCP schema.",
        ),
        binding(
            "workspace.read",
            CatalogRead,
            "Call a discovered read-only Google tool with native JSON arguments.",
        ),
    )
    return ToolFamily("workspace", tuple(b.spec for b in bindings), bindings)
