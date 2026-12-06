"""The scoped Nexus work capability. Jarvis never handles authored state."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal, cast
from urllib.parse import urlsplit
from uuid import UUID

import httpx

WorkKind = Literal["todo", "habit", "card"]


class WorkRequestError(Exception):
    def __init__(self, status: int, code: str, message: str | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message

    @property
    def retryable(self) -> bool:
        return self.status not in {404, 409, 422}


def nexus_origin(value: str) -> str:
    parts = urlsplit(value)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.path not in {"", "/"}
        or parts.query
        or parts.fragment
    ):
        raise ValueError("Nexus origin must be an HTTPS origin")
    return value.rstrip("/")


class NexusWork:
    def __init__(self, http: httpx.AsyncClient, origin: str, token: str) -> None:
        self._http = http
        self.origin = nexus_origin(origin)
        self._headers = {"Authorization": "Bearer " + token}

    async def request(
        self,
        method: Literal["GET", "POST"],
        path: str,
        *,
        query: Mapping[str, str | int] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            reply = await self._http.request(
                method,
                self.origin + "/api/integrations/jarvis/work" + path,
                params=query,
                json=body,
                headers=self._headers,
                timeout=4.0,
                follow_redirects=False,
            )
        except httpx.RequestError:
            raise WorkRequestError(503, "nexus_unavailable") from None
        try:
            data = cast(dict[str, Any] | None, reply.json())
        except ValueError:
            data = None
        if reply.is_success and isinstance(data, dict):
            return data
        if reply.status_code in {401, 403}:
            raise WorkRequestError(503, "nexus_work_access_denied")
        if reply.status_code in {404, 409, 422}:
            raw = data.get("error") if isinstance(data, dict) else None
            detail: dict[str, Any] = (
                cast(dict[str, Any], raw) if isinstance(raw, dict) else {}
            )
            code = detail.get("code")
            reason = detail.get("message")
            if not isinstance(code, str):
                code = {
                    404: "not_found",
                    409: "work_conflict",
                    422: "invalid_work_change",
                }[reply.status_code]
            raise WorkRequestError(
                reply.status_code, code, reason if isinstance(reason, str) else None
            )
        raise WorkRequestError(503, "nexus_unavailable")

    async def item(self, identifier: UUID, **query: str) -> dict[str, Any]:
        return await self.request("GET", f"/items/{identifier}", query=query)

    async def index(self) -> dict[str, Any]:
        """Follow server cursors; restart a changed index at most once."""
        query: dict[str, str | int] = {"limit": 100}
        for restart in range(2):
            try:
                first = await self.request("GET", "/items", query=query)
                items = list(first["items"])
                cursor = first["next_cursor"]
                while cursor is not None:
                    page = await self.request(
                        "GET",
                        "/items",
                        query={**query, "cursor": cursor},
                    )
                    items.extend(page["items"])
                    cursor = page["next_cursor"]
                return {**first, "items": items}
            except WorkRequestError as exc:
                if exc.status != 409 or restart:
                    raise
        raise AssertionError("index retry loop exhausted")

    async def command(self, envelope: dict[str, Any]) -> dict[str, Any]:
        return await self.request("POST", "/commands", body=envelope)

    def href(self, path: str) -> str:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("work link must be a Nexus-relative path")
        return self.origin + path

    def page_id(self, href: str) -> str:
        parts = urlsplit(href)
        origin = urlsplit(self.origin)
        if (
            (parts.scheme, parts.netloc) != (origin.scheme, origin.netloc)
            or parts.query
            or parts.fragment
        ):
            raise ValueError("supply an exact Nexus page link")
        name, _, value = parts.path.rpartition("/")
        if name != "/pages":
            raise ValueError("supply an exact Nexus page link")
        return str(UUID(value))
