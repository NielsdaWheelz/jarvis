"""Scheduled occurrence admission, local publication and acknowledgement."""

from __future__ import annotations

import hashlib
import re
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from llm_agent_kernel import input_batch
from llm_tools import PromptSections, canonical_json_bytes, render_prompt
from pydantic import TypeAdapter
from sqlalchemy import RowMapping, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.db import work_occurrence, work_reminder
from jarvis.input_framing import host_input
from jarvis.messages import StoredMessage, append_waking_input, latest_control
from jarvis.nexus_work import NexusWork, WorkRequestError
from jarvis.ownership import Database, lock_conversation
from jarvis.work_schedule import (
    IntervalRule,
    RepeatRule,
    due_window,
    resolve_civil,
    resolve_occurrence,
)

_REPEAT = TypeAdapter[RepeatRule](RepeatRule)
_PENDING = work_occurrence.c.disposition.is_(None)
_FRAME_LIMIT = 65536


def _repeat(row: RowMapping) -> RepeatRule | None:
    return _REPEAT.validate_python(row["repeat"]) if row["repeat"] is not None else None


def _expiry(row: RowMapping, as_of: datetime) -> datetime | None:
    until = row["wake_until"]
    if until is None or until == date.max:
        return None
    zone = ZoneInfo(row["zone"])
    if as_of.astimezone(zone).date() > until:
        return as_of
    midnight = until + timedelta(days=1)
    expires = resolve_civil(midnight, time.min, zone)
    if expires < as_of:
        expires = resolve_civil(midnight, time.min, zone, fold=1)
    return expires


def _render_wake(
    message: StoredMessage, metadata: dict[str, Any], brief: str, as_of: datetime
) -> str:
    def fits(inline: str) -> bool:
        frame = PromptSections(
            (
                input_batch(
                    (host_input(replace(message, text=inline)),),
                    as_of,
                    render_source_timestamps=True,
                    render_batch_as_of=True,
                ),
            )
        )
        return len(render_prompt(frame).encode()) <= _FRAME_LIMIT

    if len(brief.encode()) <= _FRAME_LIMIT:
        inline = canonical_json_bytes({**metadata, "text": brief}).decode()
        if fits(inline):
            return inline
    continuation = canonical_json_bytes(
        {
            **metadata,
            "continuation": (
                "read work.wake_text for this host input id at offset 0 "
                "and continue to the end before dependent action."
            ),
        }
    ).decode()
    # Wording is capped at 8192 bytes. JSON/XML escaping fits with the metadata.
    if not fits(continuation):
        raise WorkRequestError(503, "invalid_wake_frame")
    return continuation


async def discard_pending(
    connection: AsyncConnection, schedule_id: UUID, now: datetime
) -> None:
    await connection.execute(
        update(work_occurrence)
        .where(work_occurrence.c.schedule_id == schedule_id, _PENDING)
        .values(disposition="discarded", retry_at=now, retries=0, brief=None)
    )


class WorkDelivery:
    def __init__(
        self, database: Database, conversation_id: str, nexus: NexusWork
    ) -> None:
        self._database = database
        self._conversation_id = conversation_id
        self._nexus = nexus

    async def _targets(
        self, connection: AsyncConnection, as_of: datetime
    ) -> tuple[datetime | None, list[tuple[datetime, RowMapping, UUID | None]]]:
        ack = await connection.scalar(
            select(func.min(work_occurrence.c.retry_at)).where(~_PENDING)
        )
        if await connection.scalar(latest_control(self._conversation_id)) == "pause":
            return ack, []
        overdue = await connection.execute(
            select(work_reminder, work_occurrence.c.id, work_occurrence.c.retry_at)
            .outerjoin(
                work_occurrence,
                (work_occurrence.c.schedule_id == work_reminder.c.schedule_id)
                & _PENDING,
            )
            .order_by(work_reminder.c.wake_at, work_reminder.c.item_id)
        )
        result: list[tuple[datetime, RowMapping, UUID | None]] = []
        for row in overdue.mappings():
            deadline = max(row["wake_at"], row["retry_at"] or row["wake_at"])
            expiry = _expiry(row, as_of)
            result.append(
                (
                    min(deadline, expiry) if expiry is not None else deadline,
                    row,
                    row["id"],
                )
            )
        return ack, result

    async def next_due_at(self, as_of: datetime) -> datetime | None:
        async with self._database.connect() as connection:
            ack, targets = await self._targets(connection, as_of)
        deadlines = [candidate for candidate, _, _ in targets]
        if ack is not None:
            deadlines.append(ack)
        return min(deadlines, default=None)

    async def recompute_calendar_wakes(self) -> None:
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            rows = await connection.execute(
                select(work_reminder).where(
                    work_reminder.c.wake_local_date.is_not(None),
                    ~select(work_occurrence.c.id)
                    .where(
                        work_occurrence.c.schedule_id == work_reminder.c.schedule_id,
                        _PENDING,
                    )
                    .exists(),
                )
            )
            for row in rows.mappings():
                rule = _repeat(row)
                if rule is None or isinstance(rule, IntervalRule):
                    raise ValueError("calendar work needs a civil repeat rule")
                resolved = resolve_occurrence(rule, row["wake_local_date"])
                if row["wake_at"] != resolved:
                    await connection.execute(
                        update(work_reminder)
                        .where(work_reminder.c.item_id == row["item_id"])
                        .values(wake_at=resolved)
                    )

    async def publish_due(self, as_of: datetime) -> UUID | None:
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("work clock must be timezone-aware")
        as_of = as_of.astimezone(UTC)
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            ack, targets = await self._targets(connection, as_of)
            if ack is not None and ack <= as_of:
                occurrence = (
                    (
                        await connection.execute(
                            select(work_occurrence)
                            .where(~_PENDING, work_occurrence.c.retry_at <= as_of)
                            .order_by(work_occurrence.c.retry_at, work_occurrence.c.id)
                            .limit(1)
                        )
                    )
                    .mappings()
                    .one()
                )
            else:
                eligible = [
                    (at, row, pending) for at, row, pending in targets if at <= as_of
                ]
                if not eligible:
                    return None
                _, reminder, pending = min(eligible, key=lambda candidate: candidate[0])
                expiry = _expiry(reminder, as_of)
                if expiry is not None and expiry <= as_of:
                    await discard_pending(connection, reminder["schedule_id"], as_of)
                    await connection.execute(
                        delete(work_reminder).where(
                            work_reminder.c.schedule_id == reminder["schedule_id"]
                        )
                    )
                    return None
                if pending is None:
                    window = due_window(
                        _repeat(reminder),
                        reminder["wake_at"],
                        reminder["wake_local_date"],
                        as_of,
                    )
                    if window is None:
                        raise ValueError("work timer selected a future occurrence")
                    day = window.scheduled_local_date
                    identity = (
                        "date:" + day.isoformat()
                        if day is not None
                        else "instant:"
                        + window.scheduled_for.isoformat(
                            timespec="microseconds"
                        ).replace("+00:00", "Z")
                    )
                    identifier = uuid5(reminder["schedule_id"], identity)
                    occurrence = (
                        (
                            await connection.execute(
                                insert(work_occurrence)
                                .values(
                                    id=identifier,
                                    schedule_id=reminder["schedule_id"],
                                    item_id=reminder["item_id"],
                                    expected_vector=reminder["invalidation"],
                                    cursor_at=reminder["wake_at"],
                                    scheduled_for=window.scheduled_for,
                                    scheduled_local_date=day,
                                    identity=identity,
                                    retry_at=as_of,
                                )
                                .returning(work_occurrence)
                            )
                        )
                        .mappings()
                        .one()
                    )
                else:
                    occurrence = (
                        (
                            await connection.execute(
                                select(work_occurrence).where(
                                    work_occurrence.c.id == pending
                                )
                            )
                        )
                        .mappings()
                        .one()
                    )

        try:
            if occurrence["disposition"] is not None:
                await self._ack(occurrence)
                return None
            claim = occurrence["claim"]
            if claim is None:
                claim = await self._claim(occurrence)
                if claim["status"] == "retired":
                    await self._retire(occurrence)
                    return None
                if claim["status"] != "admitted":
                    raise WorkRequestError(503, "claim_settled_before_publication")
                if not await self._save_claim(occurrence["id"], claim=claim):
                    return None
            brief = occurrence["brief"]
            if brief is None:
                brief = await self._brief(occurrence["id"], claim)
                if not await self._save_claim(occurrence["id"], brief=brief):
                    return None
            return await self._publish(occurrence, claim, brief, as_of)
        except WorkRequestError:
            await self._defer(occurrence, max(as_of, datetime.now(UTC)))
            return None

    async def _save_claim(self, identifier: UUID, **values: Any) -> bool:
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            matched = await connection.scalar(
                update(work_occurrence)
                .where(work_occurrence.c.id == identifier, _PENDING)
                .values(**values)
                .returning(work_occurrence.c.id)
            )
        return matched is not None

    async def _claim(self, occurrence: RowMapping) -> dict[str, Any]:
        result = await self._nexus.request(
            "POST",
            "/claims",
            body={
                "occurrence_id": str(occurrence["id"]),
                "item_id": str(occurrence["item_id"]),
                "schedule_id": str(occurrence["schedule_id"]),
                "expected_vector": occurrence["expected_vector"],
            },
        )
        status = result.get("status")
        if (
            result.get("occurrence_id") != str(occurrence["id"])
            or status not in ("retired", "admitted", "settled")
            or (
                status != "retired"
                and result.get("item_id") != str(occurrence["item_id"])
            )
        ):
            raise WorkRequestError(503, "invalid_claim")
        if status == "admitted":
            try:
                account_day = date.fromisoformat(result["account_day"])
            except (KeyError, TypeError, ValueError):
                raise WorkRequestError(503, "invalid_claim_day") from None
            if (
                result["account_day"] != account_day.isoformat()
                or result.get("kind") not in ("todo", "habit")
                or "checked" not in result
                or (
                    result["checked"] is not None
                    and type(result["checked"]) is not bool
                )
                or type(result.get("byte_count")) is not int
                or result["byte_count"] < 0
                or not isinstance(result.get("digest"), str)
                or re.fullmatch(r"[0-9a-f]{64}", result["digest"]) is None
            ):
                raise WorkRequestError(503, "invalid_claim_snapshot")
        return result

    async def _brief(self, identifier: UUID, claim: dict[str, Any]) -> str:
        digest = hashlib.sha256()
        chunks: list[str] = []
        cursor = None
        byte_count = 0
        end = 0
        while True:
            chunk = await self._nexus.request(
                "GET",
                f"/claims/{identifier}/text",
                query={"cursor": cursor} if cursor is not None else None,
            )
            text = chunk.get("text")
            following = chunk.get("next_cursor")
            if not isinstance(text, str) or (
                following is not None and not isinstance(following, str)
            ):
                raise WorkRequestError(503, "invalid_claim_chunk")
            try:
                encoded = text.encode("utf-8")
            except UnicodeEncodeError:
                raise WorkRequestError(503, "invalid_claim_chunk") from None
            byte_count += len(encoded)
            if (
                chunk.get("start") != end
                or chunk.get("end") != end + len(text)
                or "next_cursor" not in chunk
                or byte_count > claim["byte_count"]
                or len(encoded) > 8192
                or (not encoded and following is not None)
            ):
                raise WorkRequestError(503, "invalid_claim_chunk")
            digest.update(encoded)
            chunks.append(text)
            end = chunk["end"]
            cursor = following
            if cursor is None:
                break
        if byte_count != claim["byte_count"] or digest.hexdigest() != claim["digest"]:
            raise WorkRequestError(503, "claim_digest_mismatch")
        return "".join(chunks)

    async def _ack(self, occurrence: RowMapping) -> None:
        identifier, disposition = occurrence["id"], occurrence["disposition"]
        # A discarded occurrence may have crashed before receiving admission.
        # Replaying the exact original claim finds out whether Nexus holds text.
        if (
            disposition == "discarded"
            and occurrence["claim"] is None
            and (await self._claim(occurrence))["status"] == "retired"
        ):
            await self._retire(occurrence)
            return
        result = await self._nexus.request(
            "POST", f"/claims/{identifier}/ack", body={"disposition": disposition}
        )
        if (
            result.get("status") != "settled"
            or result.get("disposition") != disposition
            or result.get("occurrence_id") != str(identifier)
        ):
            raise WorkRequestError(503, "invalid_work_ack")
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            target = (work_occurrence.c.id == identifier) & (
                work_occurrence.c.disposition == disposition
            )
            await connection.execute(
                update(work_occurrence).where(target).values(retry_at=None)
                if disposition == "published"
                else delete(work_occurrence).where(target)
            )

    async def _retire(self, occurrence: RowMapping) -> None:
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            await connection.execute(
                delete(work_reminder).where(
                    work_reminder.c.schedule_id == occurrence["schedule_id"],
                    work_reminder.c.wake_at == occurrence["cursor_at"],
                )
            )
            await connection.execute(
                delete(work_occurrence).where(
                    work_occurrence.c.id == occurrence["id"],
                    work_occurrence.c.disposition.is_distinct_from("published"),
                )
            )

    async def _defer(self, occurrence: RowMapping, as_of: datetime) -> None:
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            await connection.execute(
                update(work_occurrence)
                .where(
                    work_occurrence.c.id == occurrence["id"],
                    work_occurrence.c.disposition.is_not_distinct_from(
                        occurrence["disposition"]
                    ),
                    work_occurrence.c.retries == occurrence["retries"],
                )
                .values(
                    retry_at=as_of
                    + timedelta(
                        seconds=min(60 * 2 ** min(occurrence["retries"], 4), 900)
                    ),
                    retries=occurrence["retries"] + 1,
                )
            )

    async def _publish(
        self, occurrence: RowMapping, claim: dict[str, Any], brief: str, as_of: datetime
    ) -> UUID | None:
        now = max(as_of, datetime.now(UTC))
        identifier = occurrence["id"]
        target = work_reminder.c.schedule_id == occurrence["schedule_id"]
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            pending = await connection.scalar(
                select(work_occurrence.c.id).where(
                    work_occurrence.c.id == identifier, _PENDING
                )
            )
            if pending is None:
                return None
            reminder = (
                (await connection.execute(select(work_reminder).where(target)))
                .mappings()
                .one_or_none()
            )
            if reminder is None or reminder["wake_at"] != occurrence["cursor_at"]:
                await discard_pending(connection, occurrence["schedule_id"], now)
                return None
            if (
                await connection.scalar(latest_control(self._conversation_id))
                == "pause"
            ):
                return None
            expires = _expiry(reminder, now)
            if expires is not None and expires <= now:
                await discard_pending(connection, occurrence["schedule_id"], now)
                await connection.execute(delete(work_reminder).where(target))
                return None
            window = due_window(
                _repeat(reminder), reminder["wake_at"], reminder["wake_local_date"], now
            )
            if window is None:
                raise ValueError("admitted work has no due occurrence")
            following = window.next_wake_at
            if following is not None and expires is not None and following >= expires:
                following = None
            scheduled_at: datetime = occurrence["scheduled_for"]
            scheduled_day = (
                scheduled_at.astimezone(ZoneInfo(reminder["zone"])).date().isoformat()
            )
            item = {
                "id": str(occurrence["item_id"]),
                "kind": claim["kind"],
                "account_day": scheduled_day,
                "checked": claim["checked"]
                if claim["account_day"] == scheduled_day
                else None,
            }
            body = {
                "record": item,
                "scheduled_for": scheduled_at.isoformat(),
                "scheduled_local_date": (
                    occurrence["scheduled_local_date"].isoformat()
                    if occurrence["scheduled_local_date"] is not None
                    else None
                ),
                "skipped_count": window.skipped_count,
                "next_wake_at": following.isoformat()
                if following is not None
                else None,
                "wording": reminder["wording"],
            }
            if item["kind"] == "habit":
                body["habit_delivery"] = (
                    "follow the reminder wording. record.account_day is the Nexus "
                    "civil day of the scheduled occurrence. for a condition about "
                    "today, use work.get with that exact date before speaking. use "
                    "a different date when the wording expressly names one or "
                    "requests the day of actual delivery. a null checked value "
                    "means the scheduled day had no admission observation. "
                    "an unavailable check is unknown."
                )
            source_id = f"{occurrence['schedule_id']}:{occurrence['identity']}"
            frame = StoredMessage(
                id=uuid4(),
                role="host",
                text="",
                source="work_wake",
                source_conversation_id=self._conversation_id,
                source_message_id=source_id,
                created_at=scheduled_at,
                parent_request_id=None,
                processed_at=None,
                processing_attempts=0,
                processing_parked_at=None,
                memory_admitted=False,
                trace={"observed_at": now.isoformat(timespec="microseconds")},
                request_state="pending",
                wait_reason=None,
                control_kind=None,
            )
            appended = await append_waking_input(
                connection,
                role="host",
                text=_render_wake(frame, body, brief, now),
                source=frame.source,
                source_conversation_id=self._conversation_id,
                source_message_id=source_id,
                created_at=scheduled_at,
                message_id=frame.id,
            )
            await connection.execute(
                update(work_occurrence)
                .where(work_occurrence.c.id == identifier)
                .values(
                    disposition="published",
                    request_id=appended.message.id,
                    brief=brief,
                    retry_at=now,
                    retries=0,
                )
            )
            if following is None:
                await connection.execute(delete(work_reminder).where(target))
            else:
                await connection.execute(
                    update(work_reminder)
                    .where(target)
                    .values(wake_at=following, wake_local_date=window.next_local_date)
                )
            return appended.message.id if appended.inserted else None
