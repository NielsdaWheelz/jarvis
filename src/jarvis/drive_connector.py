"""Agent-side Drive resource observations and bound file transfers."""

from __future__ import annotations

from typing import BinaryIO, Protocol, cast
from urllib.parse import quote

from llm_tools import canonical_json_bytes
from pydantic import BaseModel, ConfigDict

from jarvis.workspace_links import workspace_link
from jarvis.workspace_mcp import Obj, Product, WorkspaceError
from jarvis.workspace_write_models import (
    DriveId,
    DriveMime,
    DrivePermission,
    DriveToken,
)

NATIVE_MIME = "application/vnd.google-apps."


class DriveCall(Protocol):
    async def __call__(
        self,
        product: Product,
        name: str,
        args: Obj,
        /,
        *,
        download: tuple[BinaryIO, int] | None = None,
    ) -> Obj: ...


class DriveFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    id: DriveId
    name: str
    mime: DriveMime
    parent: DriveId | None
    modified: str | None
    size: int | None
    etag: DriveToken | None
    owner: str | None
    visibility: str | None
    shared_drive: DriveId | None
    trashed: bool | None
    capabilities: dict[str, bool] | None
    url: str | None

    @property
    def native(self) -> bool:
        return self.mime.startswith(NATIVE_MIME)

    @classmethod
    def observed(cls, raw: Obj, id: str | None = None) -> DriveFile:
        identified = raw.get("id")
        if not isinstance(identified, str) or (id is not None and identified != id):
            raise ValueError("drive file identity mismatch")
        size = raw.get("fileSize")
        if size is not None and (
            not isinstance(size, str)
            or not size.isascii()
            or not size.isdecimal()
            or len(size) > 19
        ):
            raise ValueError("invalid drive file size")
        name = raw.get("title")
        if not isinstance(name, str) or not 0 < len(name.encode()) <= 4096:
            raise ValueError("invalid drive title")
        return cls.model_validate(
            {
                "id": identified,
                "name": name,
                "mime": raw.get("mimeType"),
                "parent": raw.get("parentId") or None,
                "size": int(size) if size is not None else None,
                "modified": raw.get("modifiedTime"),
                "etag": raw.get("etag") or None,
                "owner": raw.get("owner") or None,
                "visibility": raw.get("visibility") or None,
                "shared_drive": raw.get("sharedDriveId") or None,
                "trashed": raw.get("trashed"),
                "capabilities": raw.get("capabilities"),
                "url": workspace_link(raw.get("viewUrl"), "drive", identified),
            }
        )


async def metadata(call: DriveCall, id: str) -> DriveFile:
    raw = await call(
        "drive",
        "get_file_metadata",
        {"fileId": id, "excludeContentSnippets": True, "includeRichMetadata": True},
    )
    item = DriveFile.observed(raw, id)
    if item.trashed is True:
        raise WorkspaceError("not_found")
    return item


def file_href(subject: str, id: str) -> str:
    return f"/files/{quote(subject, safe='')}/{quote(id, safe='')}"


def permissions(raw: Obj, source: str) -> tuple[DrivePermission, ...]:
    rows = raw.get("permissions")
    if not isinstance(rows, list):
        raise ValueError("invalid drive permission list")
    values: list[DrivePermission] = []
    for permission in cast(list[object], rows):
        if not isinstance(permission, dict):
            raise ValueError("invalid drive permission")
        row = cast(Obj, permission)
        values.append(
            DrivePermission.model_validate(
                {
                    "source": source,
                    "id": row.get("id"),
                    "role": row.get("role"),
                    "type": row.get("type"),
                    "address": row.get("emailAddress"),
                    "domain": row.get("domain"),
                    "view": row.get("view"),
                    "space": row.get("chatSpaceId"),
                    "expires_at": row.get("expirationTime"),
                    "pending_owner": row.get("pendingOwner"),
                },
                strict=True,
            )
        )
    return tuple(sorted(values, key=lambda p: canonical_json_bytes(p.model_dump())))


async def fetch_binary(
    call: DriveCall,
    id: str,
    export_type: str | None,
    destination: BinaryIO,
    maximum: int,
) -> tuple[DriveFile, int, str]:
    original = await metadata(call, id)
    if original.native and export_type is None:
        raise WorkspaceError("explicit_export_required")
    if not original.native and export_type is not None:
        raise WorkspaceError("export_requires_native_file")
    if original.etag is None:
        raise WorkspaceError("file_revision_unavailable")
    if not original.native and original.size is not None and original.size > maximum:
        raise WorkspaceError("too_large")
    arguments: Obj = {"fileId": id}
    if export_type is not None:
        arguments["exportMimeType"] = export_type
    material = await call(
        "drive", "download_file_content", arguments, download=(destination, maximum)
    )
    size = material["size"]
    digest = material["sha256"]
    if type(size) is not int or not isinstance(digest, str):
        raise WorkspaceError("invalid_response")
    if (
        material["id"] != id
        or material["mimeType"] != (export_type or original.mime)
        or (export_type is not None and material["title"] != original.name)
    ):
        raise WorkspaceError("source_changed")
    if not original.native and original.size is not None and size != original.size:
        raise WorkspaceError("source_changed")
    current = await metadata(call, id)
    if (
        original.etag != current.etag
        or original.name != current.name
        or original.mime != current.mime
        or original.size != current.size
    ):
        raise WorkspaceError("source_changed")
    return current, size, digest
