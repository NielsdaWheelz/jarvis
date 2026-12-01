"""Owner-operated draft edits. Gmail holds the body, postgres fences each effect."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from typing import Any, Literal
from uuid import UUID, uuid4

from llm_tools import canonical_json_bytes
from sqlalchemy import and_, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis._model import ClosedModel
from jarvis.db import mail_editor_operation as operation
from jarvis.mail_files import MAIL_MAX_BYTES, MailFile, Sha256
from jarvis.mail_revisions import EditableDraft
from jarvis.owner_draft import (
    EditCommand,
    Keep,
    LiveDraft,
    MailError,
    PreparedMail,
    Upload,
    prepare,
)
from jarvis.owner_gmail import OwnerGmail
from jarvis.ownership import Database, DeploymentOwnershipDefect


class ResolveSave(ClosedModel):
    operation_id: UUID
    version: Sha256


class SendReview(ClosedModel):
    version: Sha256 | Literal["as_drafted"]


class SendChoice(ClosedModel):
    choice: Literal["approve", "cancel"]


type FileParts = tuple[tuple[MailFile, bytes], ...]
type Payload = dict[str, Any]
type Reply = tuple[int, Payload]


class EditorFailure(Exception):
    def __init__(self, status: int, reason: str, **fields: object) -> None:
        self.status = status
        self.body: Payload = {"state": "failed", "reason": reason, **fields}
        super().__init__(reason)


def mail_failure(err: MailError) -> EditorFailure:
    reason = err.reason
    status = {
        # The viewer treats 401/403 as loss of access to the home itself.
        "reconnect_required": 424,
        "permission_denied": 424,
        "draft_missing": 410,
        "too_large": 413,
        "rate_limited": 429,
        "temporary": 503,
        "provider_error": 502,
        "draft_changed": 409,
    }.get(reason, 422)
    failure = EditorFailure(status, reason)
    if reason == "reconnect_required":
        failure.body["state"] = reason
    if err.retry_after is not None:
        failure.body["retry_after"] = err.retry_after
    return failure


def _digest(value: object) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def _version(
    target: EditableDraft, grant: UUID, generation: int, live: LiveDraft
) -> str:
    return _digest(
        (
            1,
            str(target.epoch),
            target.google_sub,
            target.draft_id,
            str(grant),
            str(live.workspace_grant),
            generation,
            live.message_id,
            live.raw_digest,
        )
    )


def _files(files: tuple[MailFile, ...]) -> list[Payload]:
    return [
        {
            "slot": slot,
            "name": f.filename,
            "type": f.media_type,
            "bytes": f.size_bytes,
            "sha256": f.sha256,
        }
        for slot, f in enumerate(files, 1)
    ]


def _key(target: EditableDraft):
    return and_(
        operation.c.google_sub == target.google_sub,
        operation.c.draft_id == target.draft_id,
    )


def _abandon_entered():
    return (
        update(operation)
        .where(operation.c.state == "entered")
        .values(
            state=operation.c.kind + "_unknown",
            updated_at=func.now(),
        )
    )


async def _row(
    conn: AsyncConnection, target: EditableDraft, *, lock: bool = False
) -> Payload:
    query = select(operation).where(_key(target))
    if lock:
        query = query.with_for_update()
    row = (await conn.execute(query)).mappings().one_or_none()
    if row is None:
        return {"generation": 0, "state": None, "operation_id": None}
    result = dict(row)
    disposition: Payload = result["provider_result"] or {}
    if (
        result["state"] == "save_unknown"
        and disposition.get("reason") == "owner_resolved_save"
    ):
        # The owner released the hold without proving the earlier write's outcome.
        result["state"] = "expired"
    return result


def _receipt(row: Payload) -> Reply:
    if row["state"] == "expired":
        raise EditorFailure(409, "operation_expired")
    result = dict(row.get("provider_result") or {})
    if "ack_id" in result:
        result["acknowledged_message_id"] = result.pop("ack_id")
    state = row["state"]
    return (
        202 if state in ("entered", "save_unknown", "send_unknown") else 200,
        {
            "state": state,
            "operation_id": str(row["operation_id"]),
            "kind": row["kind"],
            **result,
        },
    )


def _prior(row: Payload, identifier: UUID, digest: str) -> Reply | None:
    if row["operation_id"] == identifier:
        if digest != row["request_digest"]:
            raise EditorFailure(409, "operation_changed")
        return _receipt(row)
    if row["state"] in ("entered", "save_unknown", "sent", "send_unknown"):
        _, receipt = _receipt(row)
        receipt.pop("reason", None)
        raise EditorFailure(409, "draft_held", **receipt)
    return None


class MailEditor:
    def __init__(self, database: Database, google: OwnerGmail, *, epoch: UUID | None):
        self.database = database
        self.google = google
        self.epoch = epoch
        self._accepting = False
        self._tasks: dict[asyncio.Task[Reply], UUID | None] = {}

    async def startup(self) -> None:
        """Called only after acquiring existing exclusive deployment ownership."""
        if self._accepting or self._tasks:
            raise RuntimeError("mail editor already active")
        async with self.database.begin() as conn:
            await conn.execute(_abandon_entered())
        self._accepting = True

    async def drain(self) -> None:
        self._accepting = False
        if self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    def _grant(self, target: EditableDraft) -> UUID:
        if not self._accepting:
            raise EditorFailure(503, "unavailable")
        if self.epoch is None or target.epoch != self.epoch:
            raise EditorFailure(409, "editor_epoch_changed")
        return self.google.grant(target)

    def _require_current(
        self, target: EditableDraft, grant: UUID, live: LiveDraft
    ) -> None:
        if not self._accepting:
            raise EditorFailure(503, "unavailable")
        self.google.require_current(target, grant, live.workspace_grant)

    async def _readrow(self, target: EditableDraft) -> Payload:
        async with self.database.begin() as conn:
            row = await _row(conn, target)
            if (
                row["state"] == "entered"
                and row["operation_id"] not in self._tasks.values()
            ):
                # Only this deployment can own a writer for a committed claim.
                await conn.execute(
                    _abandon_entered().where(
                        _key(target),
                        operation.c.generation == row["generation"],
                        operation.c.operation_id == row["operation_id"],
                    )
                )
                return await _row(conn, target)
            return row

    async def _observe(
        self, target: EditableDraft, grant: UUID, row: Payload
    ) -> LiveDraft:
        live = await self.google.read(target, grant)
        checked = await self._readrow(target)
        self._require_current(target, grant, live)
        if (
            checked["generation"] != row["generation"]
            or checked["state"] != row["state"]
        ):
            raise EditorFailure(409, "stale_version")
        return live

    async def current(self, target: EditableDraft) -> Payload:
        grant = self._grant(target)
        return await self._draft(target, grant, await self._readrow(target))

    async def _draft(self, target: EditableDraft, grant: UUID, row: Payload) -> Payload:
        if row["state"] in ("sent", "send_unknown", "entered"):
            return {**_receipt(row)[1], "account": target.account}
        live = await self._observe(target, grant, row)
        data = self._current(target, grant, row["generation"], live)
        if row["state"] == "save_unknown":
            data.update(_receipt(row)[1])
            data["desired_observed"] = live.semantic_digest == row["desired_digest"]
        return data

    @staticmethod
    def _current(
        target: EditableDraft, grant: UUID, generation: int, live: LiveDraft
    ) -> Payload:
        return {
            "state": "ready",
            "account": target.account,
            "version": _version(target, grant, generation, live),
            "from": {
                "name": live.snapshot.sender_name,
                "address": live.snapshot.sender,
            },
            **live.snapshot.model_dump(
                mode="json", include={"to", "cc", "bcc", "subject"}
            ),
            "body": live.body,
            "quote": live.quote,
            "threaded": live.snapshot.in_reply_to is not None,
            "files": _files(live.snapshot.files),
            "as_drafted": (
                live.message_id == target.draft_message_id
                and live.raw_digest == target.draft_raw_digest
            ),
        }

    async def file(
        self, target: EditableDraft, version: str, slot: int
    ) -> tuple[MailFile, bytes]:
        grant = self._grant(target)
        row = await self._readrow(target)
        if row["state"] in ("entered", "sent", "send_unknown"):
            raise EditorFailure(409, "stale_version")
        live = await self._observe(target, grant, row)
        if version != _version(target, grant, row["generation"], live):
            raise EditorFailure(409, "stale_version")
        if not 1 <= slot <= len(live.snapshot.files):
            raise EditorFailure(404, "missing_file")
        return live.snapshot.files[slot - 1], live.parts[slot - 1]

    async def status(self, target: EditableDraft, identifier: UUID) -> Reply:
        self._grant(target)
        row = await self._readrow(target)
        if row["operation_id"] != identifier:
            raise EditorFailure(409 if row["generation"] else 404, "operation_expired")
        return _receipt(row)

    @staticmethod
    def _review_card(draft: Payload, identifier: str) -> Payload:
        return {
            "draft": draft,
            "approval": {
                "id": identifier,
                "operation_id": identifier,
                "prompt": "send this email?",
                "choices": [{"value": "approve", "label": "approve send"}],
            },
        }

    async def pending_send(self, target: EditableDraft) -> Payload:
        grant = self._grant(target)
        row = await self._readrow(target)
        review = row.get("send_review")
        if review is None:
            return {}
        draft = await self._draft(target, grant, row)
        if draft["state"] != "ready" or draft["version"] != review["version"]:
            return {}
        return self._review_card(draft, review["id"])

    async def review_send(self, target: EditableDraft, review: SendReview) -> Payload:
        grant = self._grant(target)
        row = await self._readrow(target)
        draft = await self._draft(target, grant, row)
        addressed = any(draft.get(field) for field in ("to", "cc", "bcc"))
        if review.version == "as_drafted":
            if draft["state"] != "ready" or not draft["as_drafted"] or not addressed:
                return {"draft": draft}
        elif draft["state"] != "ready" or draft["version"] != review.version:
            raise EditorFailure(409, "stale_version")
        if not addressed:
            raise EditorFailure(422, "invalid_envelope")
        async with self.database.begin() as conn:
            await conn.execute(
                insert(operation)
                .values(google_sub=target.google_sub, draft_id=target.draft_id)
                .on_conflict_do_nothing()
            )
            locked = await _row(conn, target, lock=True)
            if (locked["generation"], locked["state"]) != (
                row["generation"],
                row["state"],
            ):
                raise EditorFailure(409, "stale_version")
            pending = locked.get("send_review")
            if pending is None or pending["version"] != draft["version"]:
                pending = {"id": str(uuid4()), "version": draft["version"]}
                await conn.execute(
                    update(operation).where(_key(target)).values(send_review=pending)
                )
        return self._review_card(draft, pending["id"])

    async def cancel_send(self, target: EditableDraft, identifier: UUID) -> None:
        self._grant(target)
        async with self.database.begin() as conn:
            row = await _row(conn, target, lock=True)
            review = row.get("send_review")
            if review is None or review["id"] != str(identifier):
                raise EditorFailure(409, "invalid_approval")
            await conn.execute(
                update(operation).where(_key(target)).values(send_review=None)
            )

    async def approve_send(self, target: EditableDraft, identifier: UUID) -> Reply:
        self._grant(target)
        row = await self._readrow(target)
        if row["operation_id"] == identifier and row["kind"] == "send":
            return _receipt(row)
        pending = row.get("send_review")
        if pending is None or pending["id"] != str(identifier):
            raise EditorFailure(409, "invalid_approval")
        return await self._run(target, identifier, pending["version"], None, ())

    async def submit(
        self,
        target: EditableDraft,
        identifier: UUID,
        cmd: EditCommand,
        uploads: FileParts,
    ) -> Reply:
        return await self._run(target, identifier, cmd.base, cmd, uploads)

    async def _run(
        self,
        target: EditableDraft,
        identifier: UUID,
        base: str,
        cmd: EditCommand | None,
        uploads: FileParts,
    ) -> Reply:
        grant = self._grant(target)
        task = asyncio.create_task(
            self._submit(target, grant, identifier, base, cmd, uploads)
        )
        self._tasks[task] = None
        task.add_done_callback(self._finished)
        return await asyncio.shield(task)

    def _finished(self, task: asyncio.Task[Reply]) -> None:
        del self._tasks[task]
        # Retrieve even when the HTTP caller disconnected.
        if not task.cancelled():
            error = task.exception()
            if error and not isinstance(error, EditorFailure | MailError):
                logging.getLogger(__name__).error(
                    "mail editor task failed: %s", type(error).__name__
                )

    async def _submit(
        self,
        target: EditableDraft,
        grant: UUID,
        identifier: UUID,
        base: str,
        cmd: EditCommand | None,
        uploads: FileParts,
    ) -> Reply:
        if cmd is None:
            digest = _digest(("approved_send", base))
        else:
            indices = [entry.upload for entry in cmd.files if isinstance(entry, Upload)]
            keep = [entry.keep for entry in cmd.files if isinstance(entry, Keep)]
            if sorted(indices) != list(range(len(uploads))) or len(set(keep)) != len(
                keep
            ):
                raise EditorFailure(422, "invalid_file")
            digest = _digest(
                (
                    1,
                    cmd.model_dump(mode="json"),
                    [meta.model_dump(mode="json") for meta, _ in uploads],
                )
            )
        row = await self._readrow(target)
        replay = _prior(row, identifier, digest)
        if replay is not None:
            return replay
        try:
            live = await self.google.read(target, grant)
        except MailError:
            if cmd is None:
                # A concurrent approval of this review may already have sent the draft.
                replay = _prior(await self._readrow(target), identifier, digest)
                if replay is not None:
                    return replay
            raise
        if base != _version(target, grant, row["generation"], live):
            raise EditorFailure(409, "stale_version")
        parts: list[tuple[MailFile, bytes]] = []
        if cmd is None:
            parts.extend(zip(live.snapshot.files, live.parts, strict=True))
        else:
            for entry in cmd.files:
                if isinstance(entry, Upload):
                    parts.append(uploads[entry.upload])
                else:
                    index = entry.keep - 1
                    if (
                        index >= len(live.snapshot.files)
                        or live.snapshot.files[index].sha256 != entry.sha256
                    ):
                        raise EditorFailure(409, "stale_file", slot=entry.keep)
                    parts.append((live.snapshot.files[index], live.parts[index]))
        if sum(f.size_bytes for f, _ in parts) > MAIL_MAX_BYTES:
            raise EditorFailure(413, "too_large")
        prepared = await asyncio.to_thread(prepare, live, cmd, tuple(parts))
        try:
            async with self.database.begin() as conn:
                await conn.execute(
                    insert(operation)
                    .values(google_sub=target.google_sub, draft_id=target.draft_id)
                    .on_conflict_do_nothing()
                )
                locked = await _row(conn, target, lock=True)
                replay = _prior(locked, identifier, digest)
                if replay is not None:
                    return replay
                if cmd is None and locked.get("send_review") != {
                    "id": str(identifier),
                    "version": base,
                }:
                    raise EditorFailure(409, "invalid_approval")
                self._require_current(target, grant, live)
                if locked["generation"] != row["generation"]:
                    raise EditorFailure(409, "stale_version")
                generation = row["generation"] + 1
                await conn.execute(
                    update(operation)
                    .where(_key(target))
                    .values(
                        generation=generation,
                        send_review=None,
                        operation_id=identifier,
                        kind=prepared.kind,
                        request_digest=digest,
                        base_revision=base,
                        desired_digest=prepared.semantic_digest,
                        state="entered",
                        provider_result=None,
                        updated_at=func.now(),
                    )
                )
                # Publish ownership before the entered claim becomes visible at commit.
                task = asyncio.current_task()
                assert task is not None
                self._tasks[task] = identifier
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise EditorFailure(409, "operation_changed") from None
            raise
        return await self._execute(grant, identifier, generation, prepared)

    async def _record(
        self,
        target: EditableDraft,
        identifier: UUID,
        generation: int,
        state: str,
        result: Payload,
    ) -> Reply:
        async with self.database.begin() as conn:
            changed = await conn.execute(
                update(operation)
                .where(
                    _key(target),
                    operation.c.operation_id == identifier,
                    operation.c.generation == generation,
                    operation.c.state == "entered",
                )
                .values(state=state, provider_result=result, updated_at=func.now())
                .returning(operation)
            )
            row = changed.mappings().one_or_none()
            if row is not None:
                return _receipt(dict(row))
            latest = await _row(conn, target)
            if latest["operation_id"] == identifier:
                return _receipt(latest)
            raise EditorFailure(409, "operation_expired")

    async def _execute(
        self, grant: UUID, identifier: UUID, generation: int, prepared: PreparedMail
    ) -> Reply:
        target = prepared.source.target
        kind = prepared.kind
        uncertain: Payload = {}
        confirmation = "acknowledged"
        acknowledged: str | None = None

        async def record(state: str, result: Payload) -> Reply:
            try:
                return await self._record(target, identifier, generation, state, result)
            except (DBAPIError, DeploymentOwnershipDefect):
                # The entered claim was committed before Google received this write.
                # A DB error cannot certify its settlement, even with Google's reply.
                logging.getLogger(__name__).warning("mail editor receipt unavailable")
                body: Payload = {
                    "state": f"{kind}_unknown",
                    "kind": kind,
                    "operation_id": str(identifier),
                    "reason": "receipt_unavailable",
                }
                if acknowledged is not None:
                    body["acknowledged_message_id"] = acknowledged
                return 202, body

        try:
            message_id = await self.google.write(grant, prepared)
        except MailError as err:
            uncertain["reason"] = err.reason
            if err.retry_after is not None:
                uncertain["retry_after"] = err.retry_after
            acknowledged = err.acknowledged_id
            if acknowledged:
                uncertain["ack_id"] = acknowledged
            if not err.uncertain:
                return await record("failed", uncertain)
            if kind == "send":
                return await record("send_unknown", uncertain)
            confirmation = "observed_match"
        except Exception:
            return await record(
                "send_unknown" if kind == "send" else "save_unknown",
                {"reason": "interrupted"},
            )
        else:
            acknowledged = message_id
            if kind == "send":
                return await record("sent", {"message_id": message_id})
            uncertain["ack_id"] = message_id
            status = await record("entered", uncertain)
            if status[1]["state"] != "entered":
                return status
        try:
            live = await self.google.read(target, grant)
            if live.semantic_digest == prepared.semantic_digest:
                if uncertain.get("ack_id") != live.message_id:
                    confirmation = "observed_match"
                result = {
                    "message_id": live.message_id,
                    "version": _version(target, grant, generation, live),
                    "files": _files(live.snapshot.files),
                    "confirmation": confirmation,
                }
                return await record("saved", result)
            uncertain["reason"] = "readback_changed"
        except MailError as err:
            uncertain["reason"] = err.reason
        except Exception:
            uncertain["reason"] = "readback_failed"
        return await record("save_unknown", uncertain)

    async def resolve_save(
        self, target: EditableDraft, decision: ResolveSave
    ) -> Payload:
        grant = self._grant(target)
        row = await self._readrow(target)
        if (
            row["operation_id"] != decision.operation_id
            or row["state"] != "save_unknown"
            or decision.operation_id in self._tasks.values()
        ):
            raise EditorFailure(409, "save_resolution_unavailable")
        live = await self.google.read(target, grant)
        if decision.version != _version(target, grant, row["generation"], live):
            raise EditorFailure(409, "stale_version")
        async with self.database.begin() as conn:
            self._require_current(target, grant, live)
            next_gen = await conn.scalar(
                update(operation)
                .where(
                    _key(target),
                    operation.c.operation_id == decision.operation_id,
                    operation.c.state == "save_unknown",
                    operation.c.generation == row["generation"],
                )
                .values(
                    generation=row["generation"] + 1,
                    provider_result={
                        **(row.get("provider_result") or {}),
                        "reason": "owner_resolved_save",
                    },
                    updated_at=func.now(),
                )
                .returning(operation.c.generation)
            )
            if next_gen is None:
                raise EditorFailure(409, "stale_version")
        return self._current(target, grant, next_gen, live)
