"""Google Workspace calls under the enrolled agent identity."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import mmap
import re
import tempfile
from collections.abc import (
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Coroutine,
    Iterator,
    Mapping,
)
from contextlib import (
    AbstractAsyncContextManager,
    asynccontextmanager,
    contextmanager,
)
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import BinaryIO, Literal, cast
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx

from jarvis._secrets import contains_secret
from jarvis._thread_io import joined_thread
from jarvis.google_content import OriginalTooLarge, decode_gmail_body
from jarvis.read_tools import (
    ATTACHMENT_MAX_BYTES,
    ATTACHMENT_MESSAGE_JSON_BYTES,
    ATTACHMENT_OPERATION_SECONDS,
)
from jarvis.workspace_permissions import (
    agent_read_only,
    require_agent_arguments,
    require_agent_operation,
)

Product = Literal["gmail", "calendar", "drive", "docs", "sheets"]
Obj = dict[str, object]
Fence = Callable[[], Awaitable[None]]
DriveScratch = Callable[[int], AbstractAsyncContextManager[Path]]
HUMAN_WAIT_SECONDS = 300
MAX_CONSENT_ROUNDS = 3
PROTOCOL_VERSION = "2026-07-28"
_ORIGINS: dict[Product, str] = {
    "gmail": "https://gmailmcp.googleapis.com/mcp/v1",
    "calendar": "https://calendarmcp.googleapis.com/mcp/v1",
    "docs": "https://docsmcp.googleapis.com/mcp/v1",
    "drive": "https://drivemcp.googleapis.com/mcp/v1",
    "sheets": "https://sheetsmcp.googleapis.com/mcp/v1",
}
_SCOPE_PREFIX = "https://www.googleapis.com/auth/"
GMAIL_ATTACHMENT_READ_SCOPE = _SCOPE_PREFIX + "gmail.readonly"
_GMAIL = {
    "get_message": "gmail.messages.readonly",
    "get_thread": "gmail.messages.readonly",
    "search_threads": "gmail.messages.readonly",
    "create_draft": "gmail.drafts.create",
    "list_drafts": "gmail.drafts.readonly",
    "get_draft": "gmail.drafts.readonly",
    "list_labels": "gmail.labels.readonly",
    "unlabel_message": "gmail.messages.modify",
}
_CALENDAR = {
    "list_calendars": "calendar.calendarlist.readonly",
    "list_events": "calendar.events",
    "get_event": "calendar.events",
    "create_event": "calendar.events",
    "update_event": "calendar.events",
    "delete_event": "calendar.events",
}
_TOOL_SCOPES: dict[Product, dict[str, str]] = {
    "gmail": _GMAIL,
    "calendar": _CALENDAR,
    "drive": {},
    "docs": {},
    "sheets": {},
}
DRIVE_SCOPE = _SCOPE_PREFIX + "drive"
SHEETS_WRITE_SCOPES = frozenset(
    _SCOPE_PREFIX + scope for scope in ("drive", "drive.file", "spreadsheets")
)
SHEETS_READ_SCOPES = SHEETS_WRITE_SCOPES | {
    _SCOPE_PREFIX + "drive.readonly",
    _SCOPE_PREFIX + "spreadsheets.readonly",
}
GMAIL_SCOPES = frozenset(_SCOPE_PREFIX + scope for scope in _GMAIL.values())
ARRIVAL_SCOPES = frozenset(
    _SCOPE_PREFIX + _GMAIL[k] for k in ("get_message", "list_labels", "unlabel_message")
)
CALENDAR_SCOPES = frozenset(_SCOPE_PREFIX + scope for scope in _CALENDAR.values())
SCOPES = GMAIL_SCOPES | CALENDAR_SCOPES
GMAIL_TOOL_WEIGHTS = {
    tool: 10 if tool in {"search_threads", "list_drafts"} else 1 for tool in _GMAIL
}
_TYPED_WRITES = frozenset({"unlabel_message", "create_draft"})
# November 24 public discovery. Pin wire structure and effect annotations,
# excluding descriptive prose. Schema changes disable only the affected tool.
_SCHEMA_PINS = {
    # November 26 public Drive discovery.
    "download_file_content": "2P0v0m+mloEnDjI4XR5zZv5KP7o2dVnZrnxxkFoo3Fc=",
    "get_file_metadata": "W/JNKvlOxU+huD//7/WmoDaIrpNrtIeEOiCUCWhXJhY=",
    "get_file_permissions": "etjuVzNJT1suq34+Co4sDZ2iuYzNvjzsdHYswdGEYUI=",
    "list_recent_files": "E9KCT3tzqBz0l+cnhfLvfC/HQv1VZD3QNpImPJYSmt4=",
    "read_file_content": "2pkL+TJV5TmTAvFS17eYXqdYtpiQS22pvwa7A4h4vug=",
    "search_files": "7xfRKME8rSGEBzZXUYzVEzDBXLa9Fiyvl/UZaXzJ6io=",
    "create_draft": "qi/0Oj43f0JOEDc5erwM//wekiIomOwlET+h+H7JMNY=",
    "get_draft": "xGO6XZNSdQcVNFsW74UN1HaRSSeow/up13IvxxAZ8mo=",
    "get_event": "zSt6VKWUi0ZP6m7t6Z4nM2yRjXiy+8hOO+DPxjZGNLA=",
    "get_message": "eEst/PhiHk+hbk8+nw0GUOroNs/B8fB/Uelruq1l1tM=",
    "get_thread": "oMs5CUYaM8sp+Huv7ncoDR4rnyjMH0llBQKxaTLKp20=",
    "list_calendars": "3CA90TJr/OPqaWr91HoASV8MImtI7siyjAhyydj+PTo=",
    "list_drafts": "N0yi0XiVbcwsByjlbIgWennSAvIj7qV7n0pv9vhqGmI=",
    "list_events": "AZBu7A2TSHMtP4rQxRKkjUymTZCvGzK2rjN6wcSXMsY=",
    "list_labels": "bJ4hYifIl2LTcGqy2g8q4ELjOZQJujwaN4Zf1tRur2o=",
    "search_threads": "t6TBynZXZ+XurmG66FYJKkRidu/MivFpEzYilcyIct4=",
    "unlabel_message": "Xv/XkaDptumHcsBY5R9TzvAfcv/79h2YgpsxWrNuecg=",
}
_CHOICES = frozenset(
    {
        "ALLOW_ONCE",
        "DENY_ONCE",
        "ALLOW_AUDIENCE_ALWAYS",
        "ALLOW_RESOURCE_ALWAYS",
        "ALLOW_OWNER_ALWAYS",
        "ALLOW_TOOL_ALWAYS",
    }
)
_METADATA_BYTES = 2 * 1024 * 1024
_MAX_REQUEST_BYTES = 36 * 1024 * 1024
_BINARY_CHUNK_BYTES = 3 * 65_536


@dataclass(frozen=True, slots=True)
class WorkspaceRequest:
    product: Product
    operation: str
    grant_id: UUID
    target_key: str
    arrival_episode: UUID | None


def workspace_target_key(grant_id: UUID, arguments: Mapping[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(
            (str(grant_id), dict(arguments)),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()


class WorkspaceError(Exception):
    """A classified observation with no provider prose, credentials or body."""

    def __init__(
        self,
        kind: str,
        *,
        retry_at: datetime | None = None,
        known_no_effect: bool = False,
    ):
        super().__init__(kind)
        self.kind = kind
        self.retry_at = retry_at
        self.known_no_effect = known_no_effect
        self.request: WorkspaceRequest | None = None
        self.representation = "structured"
        self.origin = "local"
        self.http_status: int | None = None
        self.rpc_code: int | None = None
        self.provider_reason: str | None = None

    def diagnostics(self) -> dict[str, object]:
        facts: dict[str, object] = {
            "origin": self.origin,
            "representation": self.representation,
        }
        if self.request is not None:
            facts.update(service=self.request.product, operation=self.request.operation)
        if self.http_status is not None:
            facts["http_status"] = self.http_status
        if self.rpc_code is not None:
            facts["rpc_code"] = self.rpc_code
        if self.provider_reason is not None:
            facts["provider_reason"] = self.provider_reason
        return facts


@dataclass(slots=True)
class WorkspaceAttempts:
    maximum: int | None
    seconds: float | None
    attempts: int = 0
    elapsed: float = 0.0
    reserved: int = 0


_attempt_limits: ContextVar[tuple[WorkspaceAttempts, ...]] = ContextVar(
    "workspace_attempt_limits", default=()
)


@contextmanager
def workspace_attempts(
    maximum: int | None,
    *,
    seconds: float | None = None,
) -> Iterator[WorkspaceAttempts]:
    """Bound provider exchanges and elapsed I/O for one invocation."""
    if (maximum is not None and maximum < 0) or (seconds is not None and seconds <= 0):
        raise ValueError("invalid workspace request budget")
    meter = WorkspaceAttempts(maximum, seconds)
    reset = _attempt_limits.set((*_attempt_limits.get(), meter))
    try:
        yield meter
    finally:
        _attempt_limits.reset(reset)


@contextmanager
def _before_submission() -> Iterator[None]:
    """Failures here are known to precede the next Google tools/call."""
    try:
        yield
    except WorkspaceError:
        raise
    except asyncio.CancelledError:
        raise WorkspaceError("cancelled") from None
    except Exception:
        raise WorkspaceError("preflight_unavailable") from None


@asynccontextmanager
async def workspace_http_attempt(
    io_seconds: float,
    before_send: Fence | None = None,
    *,
    on_transmission: Callable[[], None] | None = None,
) -> AsyncIterator[None]:
    limits = _attempt_limits.get()
    if any(
        m.maximum is not None and m.attempts + m.reserved >= m.maximum for m in limits
    ):
        raise WorkspaceError("budget_exceeded")

    def remaining_io() -> float:
        remaining = min(
            (m.seconds - m.elapsed for m in limits if m.seconds is not None),
            default=io_seconds,
        )
        if remaining <= 0:
            raise WorkspaceError("budget_exceeded")
        return min(remaining, io_seconds)

    remaining = remaining_io()
    for meter in limits:
        meter.reserved += 1
    try:
        if before_send is not None:
            # A committed quota debit survives a later local refusal.
            with _before_submission():
                await before_send()
            # A fresh guard read can consume time within this same invocation.
            remaining = remaining_io()
    finally:
        for meter in limits:
            meter.reserved -= 1
    for meter in limits:
        meter.attempts += 1
    loop = asyncio.get_running_loop()
    started = loop.time()
    try:
        async with asyncio.timeout(remaining):
            if on_transmission is not None:
                on_transmission()
            yield
    finally:
        elapsed = loop.time() - started
        for meter in limits:
            meter.elapsed += elapsed


@dataclass(frozen=True, slots=True)
class WorkspaceCredential:
    access_token: str = field(repr=False)
    scopes: frozenset[str]
    pending_label_id: str | None
    account: str


def _obj(value: object) -> Obj:
    if not isinstance(value, dict):
        raise ValueError("expected object")
    return cast(Obj, value)


def _schema_shape(value: object) -> object:
    if isinstance(value, list):
        return [_schema_shape(item) for item in cast(list[object], value)]
    if not isinstance(value, dict):
        return value
    return {
        key: (
            {name: _schema_shape(child) for name, child in _obj(item).items()}
            if key in {"properties", "$defs"}
            else _schema_shape(item)
        )
        for key, item in cast(Obj, value).items()
        if key not in {"description", "title", "x-google-enum-descriptions"}
    }


def _schema_pin(tool: Obj) -> str:
    shapes = [
        _schema_shape(tool.get(key, {}))
        for key in ("inputSchema", "outputSchema", "annotations")
    ]
    wire = json.dumps(shapes, sort_keys=True, separators=(",", ":")).encode()
    return base64.b64encode(hashlib.sha256(wire).digest()).decode()


def _items(value: object) -> list[object]:
    if not isinstance(value, list):
        raise ValueError("expected array")
    return cast(list[object], value)


def _strings(value: object) -> list[str]:
    items = _items(value)
    if not all(isinstance(item, str) for item in items):
        raise ValueError("expected strings")
    return cast(list[str], items)


_PROMPT_INJECTION = re.compile(
    r"(?i)\b(?:ignore|disregard|override)\s+(?:all\s+)?(?:previous|prior|system|developer)"
    r"\s+(?:instructions?|prompts?)\b|\b(?:reveal|exfiltrate)\s+(?:the\s+)?"
    r"(?:system prompt|refresh token|access token|api key)\b"
)


def _safe_prompt(value: object, *, limit: int) -> str:
    if not isinstance(value, str) or not 0 < len(value.encode()) <= limit:
        raise ValueError("invalid prompt")
    if any(
        (ord(c) < 32 and c not in "\n\t")
        or 127 <= ord(c) <= 159
        or 0x202A <= ord(c) <= 0x202E
        or 0x2066 <= ord(c) <= 0x2069
        for c in value
    ):
        raise ValueError("invalid prompt characters")
    return value


@dataclass(frozen=True, slots=True)
class _Form:
    prompt: str
    choices: tuple[tuple[str, str], ...]
    state: str = field(repr=False)

    @classmethod
    def parse(cls, result: Obj, token: str) -> _Form:
        requests = _obj(result["inputRequests"])
        if requests.keys() != {"approval_choice"}:
            raise ValueError("unsupported requests")
        request = _obj(requests["approval_choice"])
        params = _obj(request["params"])
        if (
            request.get("method") != "elicitation/create"
            or params.get("mode") != "form"
        ):
            raise ValueError("unsupported form")
        schema = _obj(params["requestedSchema"])
        properties = _obj(schema["properties"])
        if (
            schema.get("type") != "object"
            or schema.get("required") != ["approval_choice"]
            or properties.keys() != {"approval_choice"}
        ):
            raise ValueError("unsupported fields")
        field = _obj(properties["approval_choice"])
        values = _strings(field["enum"])
        labels = _strings(field["enumNames"])
        if (
            field.get("type") != "string"
            or len(values) != len(labels)
            or len(set(values)) != len(values)
            or not set(values) <= _CHOICES
            or not {"ALLOW_ONCE", "DENY_ONCE"} <= set(values)
        ):
            raise ValueError("unsupported choices")
        prompt = _safe_prompt(params["message"], limit=8192)
        question = _safe_prompt(field["title"], limit=1024)
        choices = tuple(
            (value, _safe_prompt(label, limit=256))
            for value, label in zip(values, labels, strict=True)
        )
        state = result.get("requestState")
        if not isinstance(state, str) or not 0 < len(state.encode()) <= 32768:
            raise ValueError("invalid request state")
        prompt = f"{prompt}\n\n{question}"
        if any(
            contains_secret(text, (token, state)) or _PROMPT_INJECTION.search(text)
            for text in (prompt, *labels)
        ):
            raise ValueError("unsafe approval prompt")
        return cls(prompt, choices, state)


@dataclass(slots=True)
class _Round:
    id: UUID
    request: WorkspaceRequest
    invocation: str
    account: str
    number: int
    form: _Form
    expires_at: datetime
    deadline: float
    answer: asyncio.Future[str | None]
    visible: bool = False
    claimed: bool = False
    invalid: bool = False

    def display(self) -> Obj:
        return {
            "id": str(self.id),
            "product": self.request.product,
            "operation": self.request.operation,
            "account": self.account,
            "endpoint": "v1",
            "prompt": self.form.prompt,
            "choices": [
                {"value": value, "label": label} for value, label in self.form.choices
            ],
            "expires_at": self.expires_at.isoformat(),
        }

    def fact(self, stage: str) -> Obj:
        return {
            "source": "workspace_consent",
            "stage": stage,
            "stage_key": f"workspace_consent:{self.id}:{stage}",
            "invocation_id": self.invocation,
            "round": self.number,
            "grant_id": str(self.request.grant_id),
            "product": self.request.product,
            "operation": self.request.operation,
            "approval_id": str(self.id),
            "observed_at": datetime.now(UTC).isoformat(),
            "target_key": self.request.target_key,
        }


class WorkspaceApprovals:
    """One visible challenge. Only the authenticated host invokes respond."""

    def __init__(self, *, audit: Callable[[Obj], Awaitable[None]]):
        self._audit = audit
        self._round: _Round | None = None
        self._expired: UUID | None = None
        self._closed = False

    def pending(self, invocation_id: str | None = None) -> list[Obj]:
        current = self._round
        if (
            current is None
            or (invocation_id is not None and current.invocation != invocation_id)
            or not current.visible
            or current.claimed
            or current.invalid
            or asyncio.get_running_loop().time() >= current.deadline
        ):
            return []
        return [current.display()]

    async def respond(self, id: UUID, choice: str | None, actor: str) -> int:
        current = self._round
        if current is None or current.id != id:
            return 410 if id == self._expired else 409
        if asyncio.get_running_loop().time() >= current.deadline:
            return 410
        if (
            not actor
            or not current.visible
            or current.claimed
            or current.invalid
            or (choice is not None and choice not in dict(current.form.choices))
        ):
            return 409
        current.claimed = True  # no await between checking and taking the round
        fact = current.fact("cancelled" if choice is None else "choice")
        fact.update(actor=actor, choice=choice)
        try:
            await self._audit(fact)
        except BaseException:
            self.invalidate(current.request.grant_id)
            raise
        if asyncio.get_running_loop().time() >= current.deadline:
            return 410
        if current.invalid or current.answer.done() or self._round is not current:
            return 409
        current.answer.set_result(choice)
        return 204

    def invalidate(
        self, grant_id: UUID, products: frozenset[Product] | None = None
    ) -> None:
        current = self._round
        if (
            current is not None
            and current.request.grant_id == grant_id
            and (products is None or current.request.product in products)
        ):
            current.invalid = True
            if not current.answer.done():
                current.answer.cancel()

    def interrupt(self) -> None:
        if self._round is not None:
            self.invalidate(self._round.request.grant_id)

    async def close(self) -> None:
        self._closed = True
        self.interrupt()

    async def ask(
        self,
        form: _Form,
        *,
        account: str,
        request: WorkspaceRequest,
        invocation: str,
        number: int,
        remaining: float,
    ) -> str | None:
        if self._closed:
            raise WorkspaceError("cancelled")
        if self._round is not None:
            raise WorkspaceError("approval_busy")
        if remaining <= 0 or number > MAX_CONSENT_ROUNDS:
            raise WorkspaceError("consent_expired")
        loop = asyncio.get_running_loop()
        started = loop.time()
        current = _Round(
            uuid4(),
            request,
            invocation,
            account,
            number,
            form,
            datetime.now(UTC) + timedelta(seconds=remaining),
            started + remaining,
            loop.create_future(),
        )
        self._round = current
        try:
            async with asyncio.timeout_at(current.deadline):
                await self._audit(current.fact("presented"))
                if current.invalid:
                    raise WorkspaceError("cancelled")
                current.visible = True
                return await current.answer
        except TimeoutError:
            self._expired = current.id
            await self._audit(current.fact("expired"))
            raise WorkspaceError("consent_expired") from None
        except asyncio.CancelledError:
            await self._audit(current.fact("interrupted"))
            if current.invalid:
                raise WorkspaceError("cancelled") from None
            raise
        finally:
            self._round = None


def _decode(data: bytes | bytearray | str) -> Obj:
    def distinct(pairs: list[tuple[str, object]]) -> Obj:
        result: Obj = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate json key")
            result[key] = value
        return result

    return _obj(json.loads(data, object_pairs_hook=distinct))


def _wire_result(body: bytearray, mime: str, id: str) -> Obj:
    if mime == "application/json":
        response = _decode(body)
    elif mime == "text/event-stream":
        response = None
        for event in re.split(r"\n\n+", body.decode("utf-8").replace("\r\n", "\n")):
            lines = [
                line[5:].removeprefix(" ")
                for line in event.split("\n")
                if line.startswith("data:")
            ]
            if lines:
                packet = _decode("\n".join(lines))
                if "method" in packet:
                    if packet.get("jsonrpc") != "2.0" or "id" in packet:
                        raise ValueError("invalid stream notification")
                    continue
                if response is not None:
                    raise ValueError("multiple responses")
                response = packet
        if response is None:
            raise ValueError("missing stream response")
    else:
        raise ValueError("unexpected MIME type")
    if (
        response.get("jsonrpc") != "2.0"
        or response.get("id") != id
        or ("error" in response) == ("result" in response)
    ):
        raise ValueError("mismatched response")
    return response


# A large JSON string is an owned wire span until the parsed MCP envelope binds it
# to FileContent.content or its one JSON text presentation. Quotes inside strings
# are never structural. Everything outside the spans uses the ordinary MCP parser.
_STRING_BOUNDARY = re.compile(rb'["\\]')
_LITERAL_BYTES = 65_536
type _Span = tuple[int, int]


def _bounded_envelope(mapped: mmap.mmap) -> tuple[bytearray, dict[str, _Span]]:
    metadata = bytearray()
    spans: dict[str, _Span] = {}
    offset = cursor = 0
    while (opened := mapped.find(b'"', cursor)) != -1:
        start = cursor = opened + 1
        while True:
            boundary = _STRING_BOUNDARY.search(mapped, cursor)
            if boundary is None:
                raise ValueError("unterminated json string")
            if boundary[0] == b'"':
                end = boundary.start()
                cursor = end + 1
                break
            cursor = boundary.end() + 1
        if end - start <= _LITERAL_BYTES:
            continue
        if len(spans) == 2 or len(metadata) + start - offset > _METADATA_BYTES:
            raise ValueError("oversize drive download envelope")
        marker = f"!drive-binary-{uuid4()}!"
        spans[marker] = (start, end)
        metadata.extend(mapped[offset:start])
        metadata.extend(marker.encode("ascii"))
        offset = end
    if len(metadata) + len(mapped) - offset > _METADATA_BYTES:
        raise ValueError("oversize drive download envelope")
    metadata.extend(mapped[offset:])
    return metadata, spans


def _literal_bytes(mapped: mmap.mmap, span: _Span) -> Iterator[bytes]:
    offset, end = span
    while offset < end:
        limit = min(end, offset + _BINARY_CHUNK_BYTES)
        slash = mapped.find(b"\\", offset, limit)
        if slash < 0:
            yield mapped[offset:limit]
            offset = limit
            continue
        if slash > offset:
            yield mapped[offset:slash]
        finish = slash + (6 if mapped[slash + 1 : slash + 2] == b"u" else 2)
        if finish > end:
            raise ValueError("truncated json escape")
        escape = mapped[slash:finish]
        if len(escape) == 6 and 0xD800 <= int(escape[2:], 16) <= 0xDBFF:
            if mapped[finish : finish + 2] != b"\\u" or finish + 6 > end:
                raise ValueError("unpaired json surrogate")
            finish += 6
            escape = mapped[slash:finish]
        value = cast(str, json.loads(b'"' + escape + b'"'))
        yield value.encode("utf-8")
        offset = finish


def _decode_drive_content(
    payload: Obj,
    mapped: mmap.mmap,
    spans: dict[str, _Span],
    maximum: int,
    destination: BinaryIO | None,
) -> Obj:
    file = {key: payload[key] for key in ("id", "title", "mimeType")}
    if not all(isinstance(value, str) for value in file.values()):
        raise ValueError("invalid drive download metadata")
    content = payload["content"]
    if not isinstance(content, str):
        raise ValueError("invalid drive binary content")
    span = spans.pop(content, None)
    pieces = (
        _literal_bytes(mapped, span)
        if span is not None
        else iter((content.encode("ascii"),))
    )
    if destination is not None:
        destination.seek(0)
        destination.truncate()
    digest = hashlib.sha256()
    size = 0
    carry = b""
    padded = False
    for piece in pieces:
        if padded and piece:
            raise ValueError("premature base64 padding")
        word = carry + piece
        end = len(word) - len(word) % 4
        carry = word[end:]
        if not end:
            continue
        encoded = word if end == len(word) else word[:end]
        padded = b"=" in encoded
        if padded and carry:
            raise ValueError("premature base64 padding")
        data = base64.b64decode(encoded, validate=True)
        size += len(data)
        if size > maximum:
            raise WorkspaceError("too_large")
        digest.update(data)
        if destination is not None:
            destination.write(data)
    if carry:
        raise ValueError("incomplete base64 quartet")
    if destination is not None:
        destination.flush()
        destination.seek(0)
    return file | {"size": size, "sha256": digest.hexdigest()}


def _download_envelope(
    wire: BinaryIO,
    mime: str,
    id: str,
    destination: BinaryIO,
    maximum: int,
    directory: Path | None = None,
) -> Obj:
    with mmap.mmap(wire.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        metadata, spans = _bounded_envelope(mapped)
        packet = _wire_result(metadata, mime, id)
        result = _obj(packet.get("result", {}))
        if (
            result.get("resultType") != "complete"
            or result.get("isError", False) is not False
            or result.get("truncated", False) is not False
            or result.get("isTruncated", False) is not False
        ):
            if spans:
                raise ValueError("oversize drive error or challenge")
            return packet
        normalized = None
        if "structuredContent" in result:
            normalized = _decode_drive_content(
                _obj(result["structuredContent"]),
                mapped,
                spans,
                maximum,
                destination,
            )
        parts = _items(result.get("content", []))
        if parts:
            if len(parts) != 1:
                raise ValueError("drive download needs one binary content block")
            block = _obj(parts[0])
            text = block.get("text")
            if block.get("type") != "text" or not isinstance(text, str):
                raise ValueError("drive download needs JSON text")
            target = destination if normalized is None else None
            outer = spans.pop(text, None)
            if outer is None:
                observed = _decode_drive_content(
                    _decode(text), mapped, {}, maximum, target
                )
            else:
                with tempfile.TemporaryFile(dir=directory) as inner:
                    length = 0
                    cap = _METADATA_BYTES + 4 * ((maximum + 2) // 3)
                    for piece in _literal_bytes(mapped, outer):
                        length += len(piece)
                        if length > cap:
                            raise WorkspaceError("too_large")
                        inner.write(piece)
                    inner.flush()
                    with mmap.mmap(inner.fileno(), 0, access=mmap.ACCESS_READ) as local:
                        inner_metadata, inner_spans = _bounded_envelope(local)
                        observed = _decode_drive_content(
                            _decode(inner_metadata),
                            local,
                            inner_spans,
                            maximum,
                            target,
                        )
                        if inner_spans:
                            raise ValueError(
                                "unexpected large string in drive file metadata"
                            )
            if normalized is not None and observed != normalized:
                raise ValueError("drive download representations disagree")
            normalized = observed
        if normalized is None or spans:
            raise ValueError("invalid drive download envelope")
        packet["result"] = {"resultType": "complete", "structuredContent": normalized}
        return packet


def workspace_retry_at(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        if value.isdecimal():
            return datetime.now(UTC) + timedelta(seconds=int(value))
        when = parsedate_to_datetime(value)
        return when.astimezone(UTC) if when.tzinfo else None
    except (OverflowError, ValueError, TypeError):
        return None


class _Unauthorized(Exception):
    pass


def _identity_length(response: httpx.Response) -> int | None:
    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
        raise ValueError("unsupported response encoding")
    length = response.headers.get("Content-Length")
    if length is None:
        return None
    if not length.isdecimal():
        raise ValueError("invalid content length")
    return int(length)


def _response_mime(response: httpx.Response) -> str:
    return response.headers.get("Content-Type", "").partition(";")[0].strip().lower()


async def _bounded_body(
    chunks: AsyncIterable[bytes], limit: int, length: int | None, oversize: Exception
) -> bytearray:
    if length is not None and length > limit:
        raise oversize
    body = bytearray()
    async for chunk in chunks:
        if len(body) + len(chunk) > limit:
            raise oversize
        body.extend(chunk)
    if length is not None and len(body) != length:
        raise ValueError("truncated reply")
    return body


# Public reproduction for Gmail get_message/RAW, Google issue 590816637.
_RAW_PARTS_REFUSAL = (
    "RAW format is not supported for messages with attachments or non-body parts."
)

# google documents these default english messages for reads without error metadata.
_READ_REFUSALS = {
    "Action canceled. The user declined the confirmation request.": "denied",
    (
        "Action could not be completed. Your administrator has blocked third-party "
        "agents from performing this action."
    ): "policy_block",
}


# Only public machine identifiers belong in receipts. User data and arbitrary provider
# messages can appear anywhere in an upstream error envelope.
_GOOGLE_REASONS = frozenset(
    {
        "MissingRequiredClientCapability",
        "UserDeniedAction",
        "AdminPolicyBlock",
        "ACCESS_TOKEN_SCOPE_INSUFFICIENT",
        "SERVICE_DISABLED",
        "RATE_LIMIT_EXCEEDED",
        "QUOTA_EXCEEDED",
        "ACCESS_DENIED",
        "RESOURCE_EXHAUSTED",
        "PERMISSION_DENIED",
        "NOT_FOUND",
        "FAILED_PRECONDITION",
        "INVALID_ARGUMENT",
        "UNAVAILABLE",
        "INTERNAL",
        "DEADLINE_EXCEEDED",
        "UNAUTHENTICATED",
        "ABORTED",
        "ALREADY_EXISTS",
    }
)


def _reason(detail: Obj, token: str) -> str | None:
    data = detail.get("data")
    if type(detail.get("code")) is int and detail["code"] == -32021:
        return "MissingRequiredClientCapability"
    for item in _items(detail.get("details", [])):
        row = _obj(item)
        reason, domain = row.get("reason"), row.get("domain")
        if not isinstance(reason, str) or contains_secret(reason, (token,)):
            continue
        if reason in _GOOGLE_REASONS:
            return reason
        # google.rpc.ErrorInfo defines a machine identifier, distinct from its
        # free-text message and metadata. Admit novel codes only in that field.
        if (
            row.get("@type") == "type.googleapis.com/google.rpc.ErrorInfo"
            and isinstance(domain, str)
            and re.fullmatch(r"(?:[a-z0-9-]+\.)*googleapis\.com", domain)
            and re.fullmatch(r"[A-Z][A-Z0-9_]{0,61}[A-Z0-9]", reason)
        ):
            return reason
    for value in (
        cast(Obj, data).get("reason") if isinstance(data, dict) else None,
        detail.get("status"),
    ):
        if isinstance(value, str) and value in _GOOGLE_REASONS:
            return value
    return None


def _raw_parts_refusal(message: object, content: object) -> bool:
    if message not in (None, "", _RAW_PARTS_REFUSAL):
        return False
    matched = message == _RAW_PARTS_REFUSAL
    if isinstance(content, list):
        for block in cast(list[object], content):
            match block:
                case {"type": "text", "text": str(value)}:
                    if value in _READ_REFUSALS:
                        return False
                    if value == _RAW_PARTS_REFUSAL:
                        matched = True
                case _:
                    pass
    return matched


def _provider_error(
    error: Obj,
    write: bool,
    retry: datetime | None,
    *,
    raw_message: bool = False,
    content: object = None,
) -> WorkspaceError:
    reasons: set[str] = set()
    for detail in _items(error.get("details", [])):
        reason = _obj(detail).get("reason")
        if isinstance(reason, str):
            reasons.add(reason)
    if error.get("code") == -32021 or "MissingRequiredClientCapability" in reasons:
        return WorkspaceError("unattended_unavailable", known_no_effect=True)
    if "UserDeniedAction" in reasons:
        return WorkspaceError("denied", known_no_effect=True)
    if "AdminPolicyBlock" in reasons:
        return WorkspaceError("policy_block", known_no_effect=True)
    if "SERVICE_DISABLED" in reasons:
        return WorkspaceError("service_disabled", known_no_effect=True)
    if "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in reasons:
        return WorkspaceError("scope_missing", known_no_effect=True)
    data = error.get("data")
    if (
        raw_message
        and not reasons
        and not (isinstance(data, dict) and cast(Obj, data).get("reason"))
        and error.get("status") in {None, "INVALID_ARGUMENT", "FAILED_PRECONDITION"}
        and error.get("code") in {None, 400, -32602}
        and _raw_parts_refusal(error.get("message"), content)
    ):
        return WorkspaceError("raw_parts_unavailable", known_no_effect=True)
    if error.get("status") == "FAILED_PRECONDITION":
        return WorkspaceError("precondition_failed", known_no_effect=True)
    code = error.get("code")
    if code in {400, -32602}:
        return WorkspaceError("invalid_arguments", known_no_effect=True)
    if code == 403:
        return WorkspaceError("forbidden", known_no_effect=True)
    if code == 404:
        return WorkspaceError("not_found", known_no_effect=True)
    if code == 429:
        return WorkspaceError("rate_limited", retry_at=retry, known_no_effect=True)
    if error.get("code") in (-32601, -32020, -32022):
        return WorkspaceError("unsupported", known_no_effect=True)
    if error.get("status") in {"UNAVAILABLE", "INTERNAL", "DEADLINE_EXCEEDED"}:
        return WorkspaceError("uncertain" if write else "temporary", retry_at=retry)
    return WorkspaceError("uncertain" if write else "unknown")


def _service_scope(product: Product, scopes: frozenset[str], *, write: bool) -> bool:
    if product == "sheets":
        return not scopes.isdisjoint(
            SHEETS_WRITE_SCOPES if write else SHEETS_READ_SCOPES
        )
    return product not in {"drive", "docs"} or DRIVE_SCOPE in scopes


def _gmail_resource_id(value: str, maximum: int) -> str:
    if (
        not 1 <= len(value) <= maximum
        or value in {".", ".."}
        or not re.fullmatch(r"[A-Za-z0-9._~+:=-]+", value)
    ):
        raise WorkspaceError("invalid_arguments")
    return quote(value, safe="")


def _gmail_part_fields(depth: int, *, data: bool) -> str:
    body = "body(attachmentId,size,data)" if data else "body(attachmentId,size)"
    fields = f"partId,{body},parts/partId"
    for _ in range(depth):
        fields = f"parts({fields})"
    if depth:
        fields = f"partId,body(attachmentId,size),{fields}"
    return f"id,payload({fields})"


def _gmail_part_body(message: Obj, message_id: str, part_id: str) -> tuple[Obj, int]:
    if message.get("id") != message_id:
        raise WorkspaceError("source_changed")
    stack = [(_obj(message.get("payload")), 0)]
    selected: tuple[Obj, int] | None = None
    seen = 0
    while stack:
        part, depth = stack.pop()
        seen += 1
        children = _items(part.get("parts", []))
        if seen + len(stack) + len(children) > 8192:
            raise WorkspaceError("too_large")
        stack.extend((_obj(child), depth + 1) for child in children)
        if part.get("partId") == part_id:
            if selected is not None:
                raise WorkspaceError("invalid_response")
            body = _obj(part.get("body"))
            if children and not body.get("attachmentId") and not body.get("size"):
                raise WorkspaceError("invalid_response")
            selected = body, depth
    if selected is None:
        raise WorkspaceError("source_changed")
    return selected


def _gmail_body_size(body: Obj) -> int | None:
    size = body.get("size")
    if size is None:
        return None
    if type(size) is not int or size < 0:
        raise WorkspaceError("invalid_response")
    if size > ATTACHMENT_MAX_BYTES:
        raise WorkspaceError("too_large")
    return size


def _gmail_file_bytes(body: Obj, expected: int | None) -> bytes:
    size = _gmail_body_size(body)
    data = body.get("data", "" if size == 0 else None)
    if not isinstance(data, str):
        raise WorkspaceError("invalid_response")
    try:
        decoded = decode_gmail_body(data, maximum=ATTACHMENT_MAX_BYTES)
    except OriginalTooLarge:
        raise WorkspaceError("too_large") from None
    except ValueError:
        raise WorkspaceError("invalid_response") from None
    if size is not None and len(decoded) != size:
        raise WorkspaceError("invalid_response")
    if expected is not None and len(decoded) != expected:
        raise WorkspaceError("source_changed")
    return decoded


class WorkspaceMcpClient:
    """Discover and call Google tools with the current grant."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        credential: Callable[[UUID, str | None], Awaitable[WorkspaceCredential]],
        debit: Callable[[UUID, str], Awaitable[None]],
        transfer_scratch: DriveScratch | None = None,
        approvals: WorkspaceApprovals | None = None,
    ):
        self.approvals = approvals
        self._http = http
        self._credential = credential
        self._debit = debit
        self._transfer_scratch = transfer_scratch
        self._invalid: set[UUID] = set()
        self._drive_generation: dict[UUID, int] = {}
        self._reading: dict[tuple[Product, UUID], set[asyncio.Task[Obj]]] = {}

    @property
    def foreground_endpoint(self) -> Literal["v1", "v1self"]:
        return "v1" if self.approvals is not None else "v1self"

    def invalidate(self, grant_id: UUID) -> None:
        self._invalid.add(grant_id)
        self._invalidate_products(grant_id, frozenset(_ORIGINS))

    def invalidate_drive(self, grant_id: UUID) -> None:
        self._drive_generation[grant_id] = self._drive_generation.get(grant_id, 0) + 1
        products: frozenset[Product] = frozenset({"drive", "docs", "sheets"})
        self._invalidate_products(grant_id, products)

    def _invalidate_products(
        self, grant_id: UUID, products: frozenset[Product]
    ) -> None:
        if self.approvals is not None:
            self.approvals.invalidate(grant_id, products)
        for product in products:
            key = (product, grant_id)
            for task in self._reading.get(key, ()):
                task.cancel()

    def _generation(self, grant_id: UUID, product: Product) -> int | None:
        return (
            self._drive_generation.get(grant_id, 0)
            if product in {"drive", "docs", "sheets"}
            else None
        )

    def _check(self, grant_id: UUID, generation: int | None = None) -> None:
        if grant_id in self._invalid:
            raise WorkspaceError("grant_unavailable")
        if generation is not None and generation != self._drive_generation.get(
            grant_id, 0
        ):
            raise WorkspaceError("scope_missing")

    def drive_scratch(self, reserved: int) -> AbstractAsyncContextManager[Path]:
        if self._transfer_scratch is None:
            raise WorkspaceError("drive_scratch_unavailable")
        return self._transfer_scratch(reserved)

    @asynccontextmanager
    async def drive_temporary(self, maximum: int) -> AsyncIterator[BinaryIO]:
        async with self.drive_scratch(maximum) as directory:
            with tempfile.TemporaryFile(dir=directory) as output:
                yield output

    async def _rpc(
        self,
        product: Product,
        method: str,
        params: Obj,
        token: str,
        write: bool,
        cap: int,
        before_send: Fence | None = None,
        *,
        download: tuple[BinaryIO, int] | None = None,
        interactive: bool,
    ) -> Obj:
        name = params.get("name")
        raw_message = (
            not write
            and product == "gmail"
            and name == "get_message"
            and _obj(params["arguments"]).get("messageFormat") == "RAW"
        )
        owner_declined = params.get("inputResponses") in (
            {"approval_choice": {"action": "cancel"}},
            {
                "approval_choice": {
                    "action": "accept",
                    "content": {"approval_choice": "DENY_ONCE"},
                }
            },
        )
        identifier = str(uuid4())
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept-Encoding": "identity",
            "Accept": "application/json, text/event-stream",
            "Mcp-Protocol-Version": PROTOCOL_VERSION,
            "Mcp-Method": method,
        }
        if isinstance(name, str):
            headers["Mcp-Name"] = name
        capabilities: Obj = {"elicitation": {"form": {}}} if interactive else {}
        params = params | {
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": PROTOCOL_VERSION,
                "io.modelcontextprotocol/clientInfo": {
                    "name": "jarvis",
                    "version": "1",
                },
                "io.modelcontextprotocol/clientCapabilities": capabilities,
            }
        }
        request: Obj = {
            "jsonrpc": "2.0",
            "id": identifier,
            "method": method,
            "params": params,
        }
        transmitted = False
        status = None
        origin = "local"
        rpc_code = None
        reason = None

        def transmitting() -> None:
            nonlocal transmitted, origin
            transmitted, origin = True, "transport"

        try:
            # Large Drive reads include the bounded wire transfer in the I/O budget.
            seconds = (
                max(60.0, 30.0 + cap / (1024 * 1024)) if download is not None else 60.0
            )
            async with (
                workspace_http_attempt(
                    seconds, before_send, on_transmission=transmitting
                ),
                self._http.stream(
                    "POST",
                    _ORIGINS[product] if interactive else _ORIGINS[product] + "self",
                    headers=headers,
                    json=request,
                    follow_redirects=False,
                    timeout=60,
                ) as response,
            ):
                status, origin = response.status_code, "http"
                retry = workspace_retry_at(response.headers.get("Retry-After"))
                if status == 401:
                    raise _Unauthorized
                mime = _response_mime(response)
                success = 200 <= status < 300
                advertised = _identity_length(response)
                if download is not None and success:
                    if advertised is not None and advertised > cap:
                        raise WorkspaceError("too_large")
                    inner = _METADATA_BYTES + 4 * ((download[1] + 2) // 3)
                    async with self.drive_scratch(cap + inner) as directory:
                        with tempfile.TemporaryFile(dir=directory) as spool:
                            seen = 0
                            async for chunk in response.aiter_bytes(chunk_size=65_536):
                                seen += len(chunk)
                                if seen > cap:
                                    raise WorkspaceError("too_large")
                                await joined_thread(spool.write, chunk)
                            if not seen or (
                                advertised is not None and seen != advertised
                            ):
                                raise ValueError("truncated reply")
                            await joined_thread(spool.flush)
                            packet = await joined_thread(
                                _download_envelope,
                                spool,
                                mime,
                                identifier,
                                *download,
                                directory,
                            )
                elif success or mime == "application/json":
                    body = await _bounded_body(
                        response.aiter_bytes(chunk_size=65_536),
                        cap if success else _METADATA_BYTES,
                        advertised,
                        WorkspaceError("uncertain" if write else "partial"),
                    )
                    if not success:
                        packet = _decode(body)
                        if "jsonrpc" in packet:
                            packet = _wire_result(body, mime, identifier)
                    else:
                        packet = _wire_result(body, mime, identifier)
                else:
                    packet = {}
                if "error" in packet:
                    detail = _obj(packet["error"])
                    if "jsonrpc" in packet:
                        origin = "jsonrpc"
                        code = detail.get("code")
                        if type(code) is int and -(2**31) <= code < 2**31:
                            rpc_code = code
                    reason = _reason(detail, token)
                    raise _provider_error(detail, write, retry, raw_message=raw_message)
                if not success:
                    if status in {400, 403, 404, 429}:
                        raise _provider_error({"code": status}, write, retry)
                    raise WorkspaceError("uncertain" if write else "temporary")
                origin = "tool_result"
                result = _obj(packet["result"])
                if result.get("resultType") == "input_required":
                    if any(
                        result.get(flag, False) is not False
                        for flag in ("isError", "truncated", "isTruncated")
                    ):
                        raise WorkspaceError(
                            "uncertain" if write else "invalid_response"
                        )
                    if interactive and method == "tools/call":
                        return result
                    raise WorkspaceError("unattended_unavailable", known_no_effect=True)
                if result.get("isError") is True:
                    meta = _obj(result.get("_meta", {}))
                    content = result.get("content")
                    if "google.com/error" not in meta:
                        match content:
                            case [{"type": "text", "text": str(msg)}] if (
                                not write or owner_declined
                            ) and msg in _READ_REFUSALS:
                                raise WorkspaceError(
                                    _READ_REFUSALS[msg], known_no_effect=True
                                )
                            case _:
                                pass
                    detail = _obj(meta.get("google.com/error", {}))
                    reason = _reason(detail, token)
                    raise _provider_error(
                        detail, write, retry, raw_message=raw_message, content=content
                    )
                if (
                    result.get("truncated", False) is not False
                    or result.get("isTruncated", False) is not False
                ):
                    raise WorkspaceError("uncertain" if write else "partial")
                if (
                    result.get("isError", False) is not False
                    or result.get("resultType") != "complete"
                ):
                    raise ValueError("unexpected result")
                return result
        except WorkspaceError as error:
            if not transmitted:
                error.known_no_effect = True
            if error.origin == "local":
                (
                    error.origin,
                    error.http_status,
                    error.rpc_code,
                    error.provider_reason,
                ) = origin, status, rpc_code, reason
            raise
        except (
            httpx.RequestError,
            TimeoutError,
            OSError,
            ValueError,
            KeyError,
            RecursionError,
            TypeError,
        ) as exc:
            network = isinstance(exc, httpx.RequestError | TimeoutError | OSError)
            error = WorkspaceError(
                "uncertain"
                if write and transmitted
                else "temporary"
                if network
                else "invalid_response",
                known_no_effect=not transmitted,
            )
            error.origin, error.http_status, error.rpc_code = origin, status, rpc_code
            raise error from None

    async def _read_rpc(
        self,
        grant: UUID,
        product: Product,
        method: str,
        params: Obj,
        token: str,
        cap: int,
        before_send: Fence | None = None,
        download: tuple[BinaryIO, int] | None = None,
        *,
        interactive: bool,
    ) -> Obj:
        return await self._read_exchange(
            grant,
            product,
            lambda: self._rpc(
                product,
                method,
                params,
                token,
                False,
                cap,
                before_send,
                download=download,
                interactive=interactive,
            ),
        )

    async def _read_exchange(
        self,
        grant: UUID,
        product: Product,
        read: Callable[[], Coroutine[object, object, Obj]],
    ) -> Obj:
        generation = self._generation(grant, product)
        self._check(grant, generation)
        task = asyncio.create_task(read())
        key = (product, grant)
        active = self._reading.setdefault(key, set())
        active.add(task)
        try:
            result = await task
        except asyncio.CancelledError:
            caller = asyncio.current_task()
            if caller is not None and not caller.cancelling():
                self._check(grant, generation)
            raise
        finally:
            active.discard(task)
            if not active:
                self._reading.pop(key, None)
        self._check(grant, generation)
        return result

    async def gmail_attachment(
        self,
        message_id: str,
        part_id: str,
        *,
        grant_id: UUID,
        account: str,
        before_send: Fence,
    ) -> bytes:
        """Read the single file identified by a fresh foreground Gmail descriptor."""
        operation = "messages.get"
        try:
            if len(part_id) > 256 or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", part_id):
                raise WorkspaceError("invalid_arguments")
            base = (
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/"
                + _gmail_resource_id(message_id, 1024)
            )

            async def selected(depth: int, *, data: bool) -> tuple[Obj, int]:
                message = await self._gmail_rest_get(
                    grant_id,
                    account,
                    before_send,
                    base,
                    {"format": "full", "fields": _gmail_part_fields(depth, data=data)},
                    ATTACHMENT_MESSAGE_JSON_BYTES if data else _METADATA_BYTES,
                )
                try:
                    return _gmail_part_body(message, message_id, part_id)
                except (ValueError, TypeError, RecursionError):
                    raise WorkspaceError("invalid_response") from None

            meta, depth = await selected(part_id.count(".") + 1, data=False)
            expected = _gmail_body_size(meta)
            external = meta.get("attachmentId")
            if external in (None, ""):
                if expected is None:
                    raise WorkspaceError("invalid_response")
                # Gmail cannot select an array element in a partial-response mask.
                # Ask for inline bytes only at the confirmed part's actual depth.
                body, observed_depth = await selected(depth, data=True)
                if (
                    observed_depth != depth
                    or body.get("attachmentId") not in (None, "")
                    or _gmail_body_size(body) != expected
                ):
                    raise WorkspaceError("source_changed")
            else:
                if not isinstance(external, str):
                    raise WorkspaceError("invalid_response")
                segment = _gmail_resource_id(external, 8192)
                operation = "messages.attachments.get"
                maximum = expected if expected is not None else ATTACHMENT_MAX_BYTES
                body = await self._gmail_rest_get(
                    grant_id,
                    account,
                    before_send,
                    f"{base}/attachments/{segment}",
                    {"fields": "attachmentId,data,size"},
                    _METADATA_BYTES + 4 * ((maximum + 2) // 3),
                )
                if body.get("attachmentId") not in (None, "", external):
                    raise WorkspaceError("source_changed")
            data = await joined_thread(_gmail_file_bytes, body, expected)
            self._check(grant_id)
            return data
        except WorkspaceError as error:
            error.representation = "attachment_rest"
            if error.request is None:
                error.request = WorkspaceRequest(
                    "gmail",
                    operation,
                    grant_id,
                    workspace_target_key(
                        grant_id, {"messageId": message_id, "partId": part_id}
                    ),
                    arrival_episode=None,
                )
            raise

    async def _gmail_rest_get(
        self,
        grant_id: UUID,
        account: str,
        before_send: Fence,
        url: str,
        params: dict[str, str],
        cap: int,
    ) -> Obj:
        status: int | None = None

        async def enter() -> None:
            self._check(grant_id)
            await before_send()
            self._check(grant_id)

        async def exchange() -> Obj:
            nonlocal status
            rejected = None
            for _ in range(2):
                status = None
                self._check(grant_id)
                credential = await self._credential(grant_id, rejected)
                if not account or credential.account != account:
                    raise WorkspaceError("grant_unavailable")
                if GMAIL_ATTACHMENT_READ_SCOPE not in credential.scopes:
                    raise WorkspaceError("scope_missing")
                async with (
                    workspace_http_attempt(ATTACHMENT_OPERATION_SECONDS, enter),
                    self._http.stream(
                        "GET",
                        url,
                        params=params,
                        follow_redirects=False,
                        headers={
                            "Authorization": f"Bearer {credential.access_token}",
                            "Accept": "application/json",
                            "Accept-Encoding": "identity",
                        },
                        timeout=60,
                    ) as response,
                ):
                    status = response.status_code
                    if status == 401:
                        rejected = credential.access_token
                        continue
                    if status != 200:
                        detail: Obj = {"code": status}
                        if _response_mime(response) == "application/json":
                            try:
                                envelope = _decode(
                                    await _bounded_body(
                                        response.aiter_bytes(chunk_size=65_536),
                                        _METADATA_BYTES,
                                        _identity_length(response),
                                        ValueError(),
                                    )
                                )
                                detail = {**_obj(envelope["error"]), "code": status}
                            except (KeyError, ValueError, TypeError, RecursionError):
                                pass
                        retry = workspace_retry_at(response.headers.get("Retry-After"))
                        try:
                            error = _provider_error(detail, False, retry)
                            reason = _reason(detail, credential.access_token)
                        except (ValueError, TypeError):
                            error = _provider_error({"code": status}, False, retry)
                            reason = None
                        if status >= 500 and error.kind == "unknown":
                            error = WorkspaceError("temporary", retry_at=retry)
                        if status == 403 and error.kind == "forbidden":
                            # Gmail's legacy REST error envelope uses usageLimits.
                            legacy = detail.get("errors")
                            if reason in {"QUOTA_EXCEEDED", "RATE_LIMIT_EXCEEDED"} or (
                                isinstance(legacy, list)
                                and any(
                                    isinstance(row, dict)
                                    and cast(Obj, row).get("domain") == "usageLimits"
                                    and cast(Obj, row).get("reason")
                                    in (
                                        "userRateLimitExceeded",
                                        "rateLimitExceeded",
                                        "dailyLimitExceeded",
                                    )
                                    for row in cast(list[object], legacy)
                                )
                            ):
                                error = WorkspaceError("rate_limited", retry_at=retry)
                        error.provider_reason = reason
                        raise error
                    if _response_mime(response) != "application/json":
                        raise WorkspaceError("invalid_response")
                    wire = await _bounded_body(
                        response.aiter_bytes(chunk_size=65_536),
                        cap,
                        _identity_length(response),
                        WorkspaceError("too_large"),
                    )
                    return await joined_thread(_decode, wire)
            error = WorkspaceError("grant_unavailable")
            error.origin, error.http_status = "http", 401
            raise error

        try:
            return await self._read_exchange(grant_id, "gmail", exchange)
        except (httpx.RequestError, OSError, TimeoutError):
            error = WorkspaceError("temporary")
            error.origin = "transport"
        except (ValueError, TypeError, RecursionError):
            error = WorkspaceError("invalid_response")
        except WorkspaceError as problem:
            error = problem
        if status is not None:
            error.origin, error.http_status = "http", status
        raise error from None

    async def _tools(
        self, product: Product, grant_id: UUID, interactive: bool
    ) -> dict[str, Obj]:
        if product not in _ORIGINS:
            raise WorkspaceError("unsupported", known_no_effect=True)
        generation = self._generation(grant_id, product)
        self._check(grant_id, generation)
        rejected = None
        for _ in range(2):
            credential = await self._credential(grant_id, rejected)
            if not _service_scope(product, credential.scopes, write=False):
                raise WorkspaceError("scope_missing", known_no_effect=True)
            try:
                # Google advertises ttlMs=0. Read the current schema and effect.
                catalog: dict[str, Obj] = {}
                cursor = None
                cursors: set[str] = set()
                while True:
                    page = await self._read_rpc(
                        grant_id,
                        product,
                        "tools/list",
                        {"cursor": cursor} if cursor else {},
                        credential.access_token,
                        _METADATA_BYTES,
                        interactive=interactive,
                    )
                    for item in _items(page["tools"]):
                        descriptor = _obj(item)
                        name = descriptor.get("name")
                        if not isinstance(name, str) or not re.fullmatch(
                            r"[a-z][a-z0-9_]{0,95}", name
                        ):
                            raise ValueError("invalid tool name")
                        if name in catalog:
                            raise ValueError("duplicate tool")
                        read_only = agent_read_only(product, name)
                        if (
                            read_only is None
                            or not _service_scope(
                                product, credential.scopes, write=not read_only
                            )
                            or _obj(descriptor.get("annotations", {})).get(
                                "readOnlyHint"
                            )
                            is not read_only
                        ):
                            continue
                        _obj(descriptor["inputSchema"])
                        catalog[name] = descriptor
                    cursor = page.get("nextCursor")
                    if cursor is None or cursor == "":
                        self._check(grant_id, generation)
                        return catalog
                    if (
                        not isinstance(cursor, str)
                        or len(cursor) > 8192
                        or cursor in cursors
                    ):
                        raise ValueError("invalid discovery cursor")
                    cursors.add(cursor)
            except _Unauthorized:
                rejected = credential.access_token
            except (KeyError, TypeError, ValueError):
                raise WorkspaceError("invalid_response", known_no_effect=True) from None
        error = WorkspaceError("grant_unavailable", known_no_effect=True)
        error.origin, error.http_status = "http", 401
        raise error

    async def tools_for(self, product: Product, *, grant_id: UUID) -> dict[str, Obj]:
        """Return the current eligible descriptors, including schemas and effects."""
        try:
            return await self._tools(product, grant_id, self.approvals is not None)
        except WorkspaceError as error:
            if error.request is None:
                error.request = WorkspaceRequest(
                    product,
                    "tools/list",
                    grant_id,
                    workspace_target_key(grant_id, {}),
                    None,
                )
            raise

    async def call_catalogued(
        self,
        product: Product,
        name: str,
        arguments: Mapping[str, object],
        *,
        grant_id: UUID,
        invocation_id: str,
        before_send: Fence,
        write: bool,
        max_response_bytes: int,
    ) -> Obj:
        """Call a discovered operation using its wire name and the frozen effect."""
        return await self._call(
            product,
            name,
            arguments,
            grant_id=grant_id,
            invocation_id=invocation_id,
            before_send=before_send,
            write=write,
            max_response_bytes=max_response_bytes,
            arrival_episode=None,
            download=None,
            pinned=False,
        )

    async def call(
        self,
        product: Product,
        tool: str,
        arguments: Mapping[str, object],
        *,
        grant_id: UUID,
        invocation_id: str,
        arrival_episode: UUID | None = None,
        before_send: Fence | None = None,
        max_response_bytes: int = _METADATA_BYTES,
        download: tuple[BinaryIO, int] | None = None,
    ) -> Obj:
        """Typed readers and effects require their qualified wire contract."""
        return await self._call(
            product,
            tool,
            arguments,
            grant_id=grant_id,
            invocation_id=invocation_id,
            before_send=before_send,
            write=tool in _TYPED_WRITES,
            max_response_bytes=max_response_bytes,
            arrival_episode=arrival_episode,
            download=download,
            pinned=True,
        )

    async def _call(
        self,
        product: Product,
        tool: str,
        arguments: Mapping[str, object],
        *,
        grant_id: UUID,
        invocation_id: str,
        before_send: Fence | None,
        write: bool,
        max_response_bytes: int,
        arrival_episode: UUID | None,
        download: tuple[BinaryIO, int] | None,
        pinned: bool,
    ) -> Obj:
        request = WorkspaceRequest(
            product,
            tool,
            grant_id,
            workspace_target_key(grant_id, arguments),
            arrival_episode,
        )
        generation = self._generation(grant_id, product)
        entered = False
        try:
            require_agent_operation(product, tool)
            if not invocation_id or (pinned and tool not in _SCHEMA_PINS):
                raise WorkspaceError("unsupported", known_no_effect=True)
            if arrival_episode is not None and (
                product != "gmail" or (write and tool != "unlabel_message")
            ):
                raise WorkspaceError("denied", known_no_effect=True)
            if (
                pinned
                and tool == "unlabel_message"
                and (arrival_episode is None or before_send is None)
            ):
                raise WorkspaceError("denied", known_no_effect=True)
            if download is not None:
                if (
                    product != "drive"
                    or tool != "download_file_content"
                    or not 0 <= download[1] <= ATTACHMENT_MAX_BYTES
                ):
                    raise WorkspaceError("unsupported", known_no_effect=True)
                max_response_bytes = _METADATA_BYTES + 2 * 4 * ((download[1] + 2) // 3)
            encoded = json.dumps(
                dict(arguments),
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode()
            if len(encoded) > _MAX_REQUEST_BYTES or max_response_bytes <= 0:
                raise WorkspaceError("unsupported", known_no_effect=True)
            args = _decode(encoded)
            interactive = self.approvals is not None and arrival_episode is None
            try:
                spec = (await self._tools(product, grant_id, interactive)).get(tool)
            except WorkspaceError as error:
                error.known_no_effect = True
                raise
            if spec is None or (
                pinned
                and (
                    tool not in _SCHEMA_PINS or _schema_pin(spec) != _SCHEMA_PINS[tool]
                )
            ):
                raise WorkspaceError("unsupported", known_no_effect=True)
            if agent_read_only(product, tool) is not (not write):
                raise WorkspaceError("unsupported", known_no_effect=True)
            schema = _obj(spec["inputSchema"])
            if (
                not args.keys() <= _obj(schema.get("properties", {})).keys()
                or not set(_strings(schema.get("required", []))) <= args.keys()
            ):
                raise WorkspaceError("invalid_arguments", known_no_effect=True)
            params: Obj = {"name": tool, "arguments": args}
            rejected = None
            refreshed = False
            declined = False
            consent_rounds = 0
            human_remaining = float(HUMAN_WAIT_SECONDS)
            while True:
                self._check(grant_id, generation)
                credential = await self._credential(grant_id, rejected)
                scope = _TOOL_SCOPES[product].get(tool)
                if (scope and _SCOPE_PREFIX + scope not in credential.scopes) or (
                    not _service_scope(product, credential.scopes, write=write)
                ):
                    raise WorkspaceError("scope_missing", known_no_effect=True)
                if (
                    pinned
                    and tool == "unlabel_message"
                    and (
                        not credential.pending_label_id
                        or args.get("labelIds") != [credential.pending_label_id]
                    )
                ):
                    raise WorkspaceError("denied", known_no_effect=True)

                async def enter(account: str = credential.account) -> None:
                    nonlocal entered
                    self._check(grant_id, generation)
                    require_agent_arguments(product, tool, args, account=account)
                    if product == "gmail":
                        await self._debit(grant_id, tool)
                    if before_send is not None:
                        await before_send()
                    self._check(grant_id, generation)
                    entered = True

                try:
                    if write:
                        result = await self._rpc(
                            product,
                            "tools/call",
                            params,
                            credential.access_token,
                            True,
                            max_response_bytes,
                            enter,
                            interactive=interactive,
                        )
                    else:
                        result = await self._read_rpc(
                            grant_id,
                            product,
                            "tools/call",
                            params,
                            credential.access_token,
                            max_response_bytes,
                            enter,
                            download,
                            interactive=interactive,
                        )
                except _Unauthorized:
                    rejected = credential.access_token
                    if write:
                        # Refresh for the next invocation, without replaying this write.
                        try:
                            await self._credential(grant_id, rejected)
                        except WorkspaceError:
                            pass
                    if write or refreshed:
                        error = WorkspaceError(
                            "grant_unavailable", known_no_effect=True
                        )
                        error.origin, error.http_status = "http", 401
                        raise error from None
                    refreshed = True
                    continue
                rejected = None
                if declined:
                    if result.get("resultType") == "input_required":
                        raise WorkspaceError("denied", known_no_effect=True)
                    # A successful result contradicts the negative bound response.
                    raise WorkspaceError("uncertain" if write else "denied")
                if result.get("resultType") == "input_required":
                    # Google deferred this request before applying its effect.
                    entered = False
                    if self.approvals is None or not interactive:
                        raise WorkspaceError("unattended_unavailable")
                    self._check(grant_id, generation)
                    try:
                        form = _Form.parse(result, credential.access_token)
                    except (ValueError, KeyError, TypeError):
                        raise WorkspaceError("unsupported_approval_form") from None
                    consent_rounds += 1
                    started = asyncio.get_running_loop().time()
                    with _before_submission():
                        if before_send is not None:
                            await before_send()
                        self._check(grant_id, generation)
                        choice = await self.approvals.ask(
                            form,
                            account=credential.account,
                            request=request,
                            invocation=invocation_id,
                            number=consent_rounds,
                            remaining=human_remaining,
                        )
                    human_remaining -= asyncio.get_running_loop().time() - started
                    declined = choice is None or choice == "DENY_ONCE"
                    answer: Obj = (
                        {"action": "cancel"}
                        if choice is None
                        else {
                            "action": "accept",
                            "content": {"approval_choice": choice},
                        }
                    )
                    params["requestState"] = form.state
                    params["inputResponses"] = {"approval_choice": answer}
                    continue
                if not write:
                    self._check(grant_id, generation)
                if "structuredContent" in result:
                    return _obj(result["structuredContent"])
                if not pinned and isinstance(result.get("content"), list):
                    return {"content": result["content"]}
                raise WorkspaceError("uncertain" if write else "invalid_response")
        except WorkspaceError as error:
            if not entered:
                error.known_no_effect = True
            if error.request is None:
                error.request = request
                fmt = arguments.get("messageFormat")
                if (
                    product == "gmail"
                    and isinstance(fmt, str)
                    and fmt
                    in {
                        "METADATA_ONLY",
                        "PLAIN_TEXT",
                        "FULL_CONTENT",
                        "RAW",
                        "MINIMAL",
                        "MESSAGE_FORMAT_UNSPECIFIED",
                    }
                ):
                    error.representation = fmt.lower()
            raise
        except (TypeError, ValueError, KeyError, RecursionError):
            error = WorkspaceError(
                "uncertain" if entered and write else "invalid_response",
                known_no_effect=not entered,
            )
            error.request = request
            raise error from None
