"""Verify the stopped handoff from the Nexus authored writer to Jarvis."""

from __future__ import annotations

from datetime import date
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from alembic.config import Config
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, text

from jarvis.database_config import OwnerScope
from jarvis.messages import latest_control
from jarvis.nexus_work import NexusWork, WorkRequestError

_DIGEST = r"^[0-9a-f]{64}$"
Digest = Annotated[str, Field(pattern=_DIGEST)]
Count = Annotated[int, Field(ge=0)]
_HISTORY_ROWS = {
    "message": "id",
    "action": "id",
    "attachment": "id",
    "native_input_delivery": "attempt_id, message_id",
}


class ImportedItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text_revision: Digest
    invalidation: dict[str, str]
    state: str
    due_date: date | None
    created_at: str
    updated_at: str


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    nexus_account: UUID
    nexus_zone: str
    jarvis_scope: OwnerScope
    jarvis_zone: str
    work_digest: Digest
    work_count: Count
    reminder_digest: Digest
    reminder_count: Count
    history: dict[str, Digest]
    nexus_items: dict[UUID, ImportedItem]


async def verify_nexus_import(nexus: NexusWork, manifest: Manifest) -> None:
    if len(manifest.nexus_items) != manifest.work_count:
        raise RuntimeError("Nexus readback does not cover the entire import")
    try:
        meta = await nexus.request("GET", "/items", query={"limit": 1})
        account = str(manifest.nexus_account)
        if meta["account_id"] != account or meta["zone"] != manifest.nexus_zone:
            raise RuntimeError(
                "installed work grant addresses the wrong Nexus account or zone"
            )
        for item_id, proof in manifest.nexus_items.items():
            detail = await nexus.item(item_id)
            expected = proof.model_dump(mode="json")
            item = detail["item"]
            if (
                detail["account_id"] != account
                or detail["zone"] != manifest.nexus_zone
                or detail["wake_invalidation_vv"] != proof.invalidation
                or detail["text_revision"] != proof.text_revision
                or item["id"] != str(item_id)
                or item["kind"] != "todo"
                or item["lifecycle"] != {"state": proof.state, "completed_on": None}
                or any(
                    item[field] != expected[field]
                    for field in ("due_date", "created_at", "updated_at")
                )
            ):
                raise RuntimeError(f"Nexus live import readback differs for {item_id}")
    except WorkRequestError as error:
        raise RuntimeError(
            f"Nexus live import readback failed ({error.code})"
        ) from None


def verify_history(db: Connection, manifest: Manifest) -> None:
    if set(manifest.history) != set(_HISTORY_ROWS):
        raise ValueError("manifest must cover every history table")
    for table, key in _HISTORY_ROWS.items():
        digest = sha256()
        with db.execute(
            text(f"SELECT to_jsonb(r)::text FROM {table} r ORDER BY {key}"),
            execution_options={"yield_per": 100},
        ) as rows:
            for value in rows.scalars():
                digest.update(value.encode())
                digest.update(b"\n")
        if manifest.history[table] != digest.hexdigest():
            raise ValueError(f"Jarvis {table} differs from the stopped backup")


def bind_migration(config: Config, db: Connection, manifest: Manifest) -> None:
    db.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
    if len(manifest.nexus_items) != manifest.work_count:
        raise ValueError("Nexus readback does not cover the entire import")
    if db.scalar(latest_control(manifest.jarvis_scope)) != "pause":
        raise ValueError("Jarvis must be held in its canonical owner pause")
    pending = db.scalar(
        text("""
            SELECT id FROM action
            WHERE tool_name LIKE 'work.%' AND status IN
                ('queued', 'awaiting_approval', 'executing', 'uncertain')
            ORDER BY id LIMIT 1
        """)
    )
    if pending is not None:
        raise ValueError(f"settle outstanding work action {pending} before cutover")
    if db.scalar(text("SELECT count(*) FROM work")) != manifest.work_count:
        raise ValueError("Jarvis work count differs from the verified Nexus import")
    verify_history(db, manifest)
    config.attributes.update(
        connection=db,
        unified_work_digest=manifest.work_digest,
        unified_work_zone=manifest.jarvis_zone,
    )


def verify_cutover(db: Connection, manifest: Manifest) -> None:
    db.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
    verify_history(db, manifest)
    if db.scalar(text("SELECT to_regclass('work')")) is not None:
        raise ValueError("the legacy work table is still present")
    count, digest = db.execute(
        text("""
            SELECT count(*), encode(sha256(convert_to(
                coalesce(jsonb_agg(to_jsonb(r) ORDER BY item_id), '[]'::jsonb)::text,
                'UTF8'
            )), 'hex')
            FROM work_reminder r
        """)
    ).one()
    if count != manifest.reminder_count or digest != manifest.reminder_digest:
        raise ValueError("reminder schedule facts failed exact readback")
