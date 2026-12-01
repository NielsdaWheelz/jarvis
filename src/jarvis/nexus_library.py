"""Jarvis's fixed-route connection to an enrolled Nexus library account."""

from __future__ import annotations

import json
from typing import Any, Literal, cast
from urllib.parse import unquote, urlsplit
from uuid import UUID

import httpx

from jarvis._stream import read_body
from jarvis.nexus_work import nexus_origin
from jarvis.ownership import Database

READ_ROUTES = {
    "nexus.search": "/search",
    "nexus.resource.inspect": "/inspect",
    "nexus.resource.read": "/read",
    "nexus.document.search": "/document-search",
    "nexus.relations.list": "/relations",
}
REFERENCE_ONLY = frozenset(
    (*READ_ROUTES, "nexus.filing.context", "nexus.import.status")
)
# The backend owns each reader's exact locator/arrival codec.
_READER_ROOTS = {
    "media",
    "notes",
    "pages",
    "libraries",
    "librarian",
    "contributors",
    "feeds",
    "podcasts",
    "x",
    "oracle",
    "oracles",
    "journal",
    "resources",
    "imports",
}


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
    ) -> None:
        self.db, self.scope, self.client = database, scope, client
        self.origin = nexus_origin(origin)
        self._headers = {
            "Authorization": "Bearer " + token,
            "Cache-Control": "no-store",
        }
        self.account_id = str(UUID(account_id))
        self.grant_id: str | None = None

    async def _request(
        self,
        method: Literal["GET", "POST"],
        path: str,
        body: dict[str, Any] | None = None,
        *,
        query: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, Any]]:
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
        self.grant_id = grant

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
            return {
                "kind": "nexus",
                "state": state,
                "title": slot["title"],
                "location_label": slot.get("location_label"),
                "href": self.reader_href(data.get("href")),
                "can_file": slot.get("filing_media_ref") is not None,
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
        body = {"media_ref": slot["filing_media_ref"]}
        if original_command_id:
            body["original_command_id"] = original_command_id
        await self.verify()
        _, result = await self._request("POST", "/filing-context", body)
        return result
