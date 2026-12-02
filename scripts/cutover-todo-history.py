"""Carry the owner's explicit historical todo links into the corresponding Nexus notes.

Run with the old writers drained, a recoverable backup, and Jarvis file reads
available. Plan, review the manifest, apply, then verify it independently.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from uuid import UUID, uuid5

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from jarvis.db import normalize_database_url
from jarvis.drive_connector import file_href
from jarvis.home_pages import HOME_ORIGIN
from jarvis.home_reads import mail_revision
from jarvis.home_refs import NativeDriveFileRef
from jarvis.nexus_work import NexusWork, WorkRequestError, nexus_origin
from jarvis.settings import HOME_SOCKET_PATH

_URL = re.compile(r"""https?://[^\s<>()\[\]{}"'`]+""")
# Work's replacement limit is measured in UTF-8 bytes.
_BATCH = 8192


class Entry(BaseModel):
    message: UUID
    kind: str
    href: str | None
    unavailable: str | None = None


class Edit(BaseModel):
    revision: str
    start: int
    addition: str
    after_hash: str


class Item(BaseModel):
    entries: list[Entry]
    original_revision: str | None
    original_hash: str | None
    already_linked: list[str]
    revision: str | None
    missing_item: bool
    edits: list[UUID] = Field(default_factory=list[UUID])
    pending: Edit | None = None


class Manifest(BaseModel):
    owner: str
    nexus_origin: str
    account: UUID
    items: dict[UUID, Item]


def write(path: Path, value: Manifest) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w") as stream:
        stream.write(value.model_dump_json(indent=2) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def digest(body: str) -> str:
    return hashlib.sha256(body.encode()).hexdigest()


async def history(
    db: AsyncConnection, owner: str, home: httpx.AsyncClient
) -> dict[UUID, list[Entry]]:
    rows = await db.execute(
        text("""
            SELECT id,role,home FROM message WHERE source_conversation_id=:scope
              AND ((role='owner' AND home->'ref'->>'kind'='todo')
                OR (role='assistant' AND source IN ('native_final','native_failure')
                    AND home->'todo_result' != 'null'::jsonb))
            ORDER BY id
        """),
        {"scope": owner},
    )
    by_item: dict[UUID, list[Entry]] = defaultdict(list)
    for delivery, role, metadata in rows:
        result: dict[str, Any] = metadata.get("todo_result") or {}
        item = UUID(metadata["ref"]["id"] if role == "owner" else result["todo_id"])
        entries = by_item[item]
        entries.append(
            Entry(message=delivery, kind=role, href=f"{HOME_ORIGIN}/m/{delivery}")
        )
        if raw := result.get("file_ref"):
            # The native result kept the exact Drive subject, id and optional page.
            file = NativeDriveFileRef.model_validate({"page": None, **raw})
            path = file_href(file.subject, file.id)
            response = await home.get(f"/api/drive/{file.subject}/{file.id}")
            reason = None
            if response.status_code in (403, 404, 410, 424):
                reason = "file_unavailable"
            else:
                response.raise_for_status()
                if response.json()["id"] != file.id:
                    raise ValueError(f"file read disagrees with delivery {delivery}")
            page = f"?page={file.page}" if file.page is not None else ""
            entries.append(
                Entry(
                    message=delivery,
                    kind="file",
                    href=HOME_ORIGIN + path + page,
                    unavailable=reason,
                )
            )
        if action := result.get("draft_ref"):
            exact = await mail_revision(db, owner, delivery, UUID(action))
            reason = (
                None
                if exact and exact["status"] in ("complete", "partial")
                else "draft_unavailable"
            )
            entries.append(
                Entry(
                    message=delivery,
                    kind="draft",
                    href=f"{HOME_ORIGIN}/mail/{delivery}/revision/{UUID(action)}",
                    unavailable=reason,
                )
            )
        elif result.get("draft_error"):
            entries.append(
                Entry(
                    message=delivery,
                    kind="draft",
                    href=None,
                    unavailable="draft_integrity",
                )
            )
    return dict(by_item)


async def note(
    nexus: NexusWork, identifier: UUID, account: UUID
) -> tuple[str, str, set[str]] | None:
    try:
        first = await nexus.item(identifier)
    except WorkRequestError as error:
        if error.status == 404:
            return None
        raise
    revision = first["text_revision"]
    body: list[str] = []
    urls: set[str] = set()
    for section in ("text", "links"):
        page = first
        while True:
            if (
                page["account_id"] != str(account)
                or page["item"]["id"] != str(identifier)
                or page["text_revision"] != revision
            ):
                raise ValueError(f"unstable Nexus read for {identifier}")
            part = page[section]
            if section == "text":
                body.append(part["text"])
            else:
                urls.update(
                    urljoin(nexus.origin, link["href"]) for link in part["items"]
                )
            if part["next_cursor"] is None:
                break
            page = await nexus.item(identifier, cursor=part["next_cursor"])
    body_text = "".join(body)
    urls.update(match.group().rstrip(".,;!:") for match in _URL.finditer(body_text))
    return revision, body_text, urls


async def convert(
    mode: str,
    path: Path,
    owner: str,
    account: UUID,
    nexus: NexusWork,
    relations: dict[UUID, list[Entry]],
    replan: UUID | None = None,
) -> Manifest:
    account_data = await nexus.request("GET", "/items", query={"limit": 1})
    if account_data["account_id"] != str(account):
        raise ValueError("work grant addresses another Nexus account")
    if mode == "plan" and replan is None:
        if path.exists():
            raise ValueError("choose a new manifest path or replan one item")
        manifest = Manifest(
            owner=owner, nexus_origin=nexus.origin, account=account, items={}
        )
    else:
        manifest = Manifest.model_validate_json(path.read_bytes())
        if (manifest.owner, manifest.nexus_origin, manifest.account) != (
            owner,
            nexus.origin,
            account,
        ):
            raise ValueError("manifest owner or endpoint differs")
        if relations.keys() != manifest.items.keys():
            raise ValueError("historical item set changed")
    for identifier, entries in sorted(relations.items()):
        if replan is not None and identifier != replan:
            continue
        current = await note(nexus, identifier, account)
        if mode == "plan":
            if replan and manifest.items[identifier].pending:
                raise ValueError("reconcile the pending command before replanning")
            revision = current[0] if current else None
            manifest.items[identifier] = Item(
                entries=entries,
                original_revision=revision,
                revision=revision,
                original_hash=digest(current[1]) if current else None,
                already_linked=sorted(
                    {
                        e.href
                        for e in entries
                        if e.href and current and e.href in current[2]
                    }
                ),
                edits=manifest.items[identifier].edits if replan else [],
                missing_item=current is None,
            )
            continue
        item = manifest.items[identifier]
        if item.entries != entries or item.missing_item != (current is None):
            raise ValueError(f"historical targets changed; replan {identifier}")
        if current is None:
            continue
        targets = {
            entry.href
            for entry in entries
            if entry.href is not None and not entry.unavailable
        }
        while True:
            revision, body, found = current
            missing = sorted(targets - found)
            edit = item.pending
            if mode == "verify":
                if edit or missing or revision != item.revision:
                    raise ValueError(f"unverified note {identifier}")
                break
            if edit is None:
                if revision != item.revision:
                    raise ValueError(f"stale text revision; replan {identifier}")
                if not missing:
                    break
                addition = ""
                for href in missing:
                    candidate = addition + "\n" + href
                    if len(candidate.encode()) > _BATCH:
                        break
                    addition = candidate
                if not addition:
                    raise ValueError(f"reference exceeds edit limit for {identifier}")
                edit = Edit(
                    revision=revision,
                    start=len(body),
                    addition=addition,
                    after_hash=digest(body + addition),
                )
                item.pending = edit
                write(path, manifest)
            # Persist the envelope before contact. Replaying it recovers a lost ack.
            command_id = uuid5(
                identifier, "jarvis-history:" + edit.revision + ":" + edit.addition
            )
            try:
                receipt = await nexus.command(
                    {
                        "command_id": str(command_id),
                        "operation": "edit_text",
                        "arguments": {
                            "id": str(identifier),
                            "text_revision": edit.revision,
                            "start": edit.start,
                            "end": edit.start,
                            "replacement": edit.addition,
                        },
                    }
                )
            except WorkRequestError as error:
                if error.status in (404, 409, 422):
                    item.pending = None
                    write(path, manifest)
                raise
            if (
                receipt.get("id"),
                receipt.get("command_id"),
                receipt.get("operation"),
            ) != (str(identifier), str(command_id), "edit_text"):
                raise ValueError(f"wrong edit receipt for {identifier}")
            current = await note(nexus, identifier, account)
            item.edits.append(command_id)
            item.pending = None
            if current is None or digest(current[1]) != edit.after_hash:
                write(path, manifest)
                raise ValueError(
                    f"readback differs after {command_id}; replan {identifier}"
                )
            item.revision = current[0]
            write(path, manifest)
    if mode == "plan":
        if replan is not None and replan not in relations:
            raise ValueError("replan id is absent from history")
        write(path, manifest)
    return manifest


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "apply", "verify"))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--replan", type=UUID, help="replace one item's stale plan")
    args = parser.parse_args()
    if args.replan and args.mode != "plan":
        parser.error("--replan is for planning only")
    owner = os.environ["JARVIS_OWNER_SCOPE"]
    account = UUID(os.environ["JARVIS_NEXUS_LIBRARY_ACCOUNT_ID"])
    db = create_async_engine(
        normalize_database_url(os.environ["JARVIS_DATABASE_URL"]),
        hide_parameters=True,
    )
    try:
        async with (
            httpx.AsyncClient(
                base_url=HOME_ORIGIN.replace("https://", "http://", 1),
                transport=httpx.AsyncHTTPTransport(
                    uds=os.environ.get("JARVIS_HOME_SOCKET_PATH", str(HOME_SOCKET_PATH))
                ),
            ) as home,
            httpx.AsyncClient() as http,
        ):
            nexus = NexusWork(
                http,
                nexus_origin(os.environ["JARVIS_NEXUS_ORIGIN"]),
                os.environ["JARVIS_NEXUS_WORK_TOKEN"],
            )
            async with db.begin() as conn:
                await conn.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                )
                relations = await history(conn, owner, home)
            manifest = await convert(
                args.mode, args.manifest, owner, account, nexus, relations, args.replan
            )
            unavailable = sum(
                entry.unavailable is not None
                for item in manifest.items.values()
                for entry in item.entries
            )
            missing = sum(item.missing_item for item in manifest.items.values())
            print(
                f"{args.mode}: {len(manifest.items)} items; {missing} missing items; "
                f"{unavailable} unavailable references. see {args.manifest}"
            )
    finally:
        await db.dispose()


if __name__ == "__main__":
    asyncio.run(main())
