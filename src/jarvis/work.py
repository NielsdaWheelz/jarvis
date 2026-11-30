"""Current work records, atomic local receipts, and scheduled input publication."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from llm_agent_kernel import input_batch
from llm_tools import (
    DeclaredToolFailure,
    PromptSections,
    ToolId,
    ToolResult,
    canonical_json_bytes,
    render_prompt,
)
from pydantic import BaseModel, TypeAdapter
from sqlalchemy import RowMapping, case, delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.actions import (
    ActionPersistenceDefect,
    StoredAction,
    complete_local_action,
    local_mutation,
)
from jarvis.db import work
from jarvis.input_framing import host_input
from jarvis.messages import append_waking_input, latest_control
from jarvis.ownership import Database, lock_conversation
from jarvis.work_schedule import (
    IntervalRule,
    Occurrence,
    RepeatRule,
    ScheduleError,
    due_window,
    first_occurrence,
    resolve_civil,
    resolve_occurrence,
)
from jarvis.work_tools import (
    ACTIVE_WORK_STATES,
    WORK_MUTATION_IDS,
    WORK_STATES,
    InvalidSchedule,
    NextUpFull,
    NotFound,
    WakeChange,
    WorkCreateInput,
    WorkDeleteInput,
    WorkError,
    WorkGetSuccess,
    WorkListSuccess,
    WorkMutationSuccess,
    WorkRecord,
    WorkState,
    WorkSummary,
    WorkUpdateInput,
    validate_work_result,
)

_REPEAT = TypeAdapter[RepeatRule](RepeatRule)
_STATE_ORDER = case(
    {state: rank for rank, state in enumerate(WORK_STATES)}, value=work.c.state
)
_DATE_ORDER = work.c.due_date.asc().nulls_last()
_TIE_BREAK = (work.c.updated_at.desc(), work.c.id)


_NO_WAKE = {
    "wake_id": None,
    "wake_at": None,
    "repeat": None,
    "wake_local_date": None,
    "wake_until": None,
}


def _record[T: BaseModel](model: type[T], row: RowMapping | dict[str, object]) -> T:
    return model.model_validate(
        {
            key: str(value) if isinstance(value := row[key], UUID) else value
            for key in model.model_fields
        }
    )


def _changes(
    arguments: WorkCreateInput | WorkUpdateInput,
    current_state: str | None,
    action: StoredAction,
    owner_zone: ZoneInfo,
) -> dict[str, object] | InvalidSchedule:
    fields: dict[str, object]
    if isinstance(arguments, WorkCreateInput):
        fields = arguments.model_dump(exclude={"wake"})
        wake = arguments.wake
    else:
        fields = {}
        assignment = None
        for change in arguments.changes:
            if isinstance(change, WakeChange):
                assignment = change
            else:
                fields[change.field] = change.value
        if (
            assignment is None
            and fields.get("state", current_state) in ACTIVE_WORK_STATES
        ):
            return fields
        wake = assignment.value if assignment is not None else None

    if wake is None:
        return {**fields, **_NO_WAKE}
    if fields.get("state", current_state) in {"done", "cancelled"}:
        return InvalidSchedule(code="inactive")
    if wake.at <= action.created_at:
        return InvalidSchedule(code="not_future_at_admission")
    try:
        occurrence = Occurrence(wake.at, None)
        if wake.repeat is not None:
            occurrence = first_occurrence(wake.repeat, wake.at)
            due_window(wake.repeat, occurrence.at, occurrence.local_date, occurrence.at)
        if (
            wake.until is not None
            and occurrence.at.astimezone(owner_zone).date() > wake.until
        ):
            return InvalidSchedule(code="after_end_date")
    except ScheduleError as exc:
        return InvalidSchedule(code=exc.code)
    return dict(
        fields,
        wake_id=action.id,
        wake_at=occurrence.at,
        wake_local_date=occurrence.local_date,
        repeat=wake.repeat.model_dump(mode="json") if wake.repeat is not None else None,
        wake_until=wake.until,
    )


class WorkStore:
    def __init__(
        self,
        database: Database,
        conversation_id: str,
        *,
        owner_timezone: str = "UTC",
    ) -> None:
        self._database = database
        self._owner_zone = ZoneInfo(owner_timezone)
        self._conversation_id = conversation_id
        self.notify_changed: Callable[[], None] = lambda: None

    async def get(self, work_id: UUID) -> WorkGetSuccess:
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            as_of = datetime.now(UTC)
            row = (
                (await connection.execute(select(work).where(work.c.id == work_id)))
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise DeclaredToolFailure(NotFound(), actual_attempts=0)
            result = WorkGetSuccess(record=_record(WorkRecord, row), as_of=as_of)
            validate_work_result(
                ToolId("work.get"),
                {"type": "Success", "value": result.model_dump(mode="json")},
            )
            return result

    async def list(
        self, states: list[WorkState], limit: int, offset: int
    ) -> WorkListSuccess:
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            as_of = datetime.now(UTC)
            total = await connection.scalar(
                select(func.count()).select_from(work).where(work.c.state.in_(states))
            )
            rows = await connection.execute(
                select(*(work.c[key] for key in WorkSummary.model_fields))
                .where(work.c.state.in_(states))
                .order_by(_STATE_ORDER, _DATE_ORDER, *_TIE_BREAK)
                .limit(limit)
                .offset(offset)
            )
            result = WorkListSuccess(
                items=[_record(WorkSummary, row) for row in rows.mappings()],
                total=total or 0,
                as_of=as_of,
            )
            validate_work_result(
                ToolId("work.list"),
                {"type": "Success", "value": result.model_dump(mode="json")},
            )
            return result

    async def web_list(self) -> dict[str, object]:
        """Read the complete active list under the writer lock."""
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            as_of = datetime.now(UTC)
            today = as_of.astimezone(self._owner_zone).date()
            rows = await connection.execute(
                select(work.c.id, work.c.title, work.c.state, work.c.due_date)
                .where(work.c.state.in_(ACTIVE_WORK_STATES))
                .order_by(_DATE_ORDER, _STATE_ORDER, *_TIE_BREAK)
            )
            sections: dict[str, list[dict[str, object]]] = {
                name: [] for name in ("due", "next_deadline", *ACTIVE_WORK_STATES)
            }
            for row in rows.mappings():
                section = row["state"]
                if (due := row["due_date"]) is not None:
                    if due <= today:
                        section = "due"
                    elif not sections["next_deadline"]:
                        section = "next_deadline"
                sections[section].append(dict(row, section=section))
        items = [item for group in sections.values() for item in group]
        return {
            "as_of": as_of,
            "timezone": self._owner_zone.key,
            "today": today,
            "offset": 0,
            "total": len(items),
            "backlog_remaining": len(sections["backlog"]),
            "items": items,
        }

    async def mutate(
        self, action_id: UUID, tool_id: ToolId, arguments: BaseModel
    ) -> ToolResult:
        async with self._database.begin() as connection:
            if tool_id not in WORK_MUTATION_IDS or not isinstance(
                arguments, WorkCreateInput | WorkUpdateInput | WorkDeleteInput
            ):
                raise ActionPersistenceDefect("work mutation has foreign input")
            stored = await local_mutation(
                connection,
                self._conversation_id,
                action_id,
                tool_id,
                arguments.model_dump(mode="json"),
            )
            if not isinstance(stored, StoredAction):
                return stored
            now = datetime.now(UTC)
            outcome = await self._apply(connection, stored, arguments, now)
            if isinstance(outcome, WorkMutationSuccess):
                result: ToolResult = {
                    "type": "Success",
                    "value": outcome.model_dump(mode="json"),
                }
            else:
                result = {"type": "Failure", "error": outcome.model_dump(mode="json")}
            validate_work_result(tool_id, result)
            await complete_local_action(connection, stored, result, now)
        if result["type"] == "Success":
            self.notify_changed()
        return result

    async def _apply(
        self,
        connection: AsyncConnection,
        action: StoredAction,
        arguments: WorkCreateInput | WorkUpdateInput | WorkDeleteInput,
        now: datetime,
    ) -> WorkMutationSuccess | WorkError:
        identifier = (
            action.id if isinstance(arguments, WorkCreateInput) else UUID(arguments.id)
        )
        target = work.c.id == identifier
        row: dict[str, object]
        if isinstance(arguments, WorkDeleteInput):
            if (
                await connection.scalar(delete(work).where(target).returning(work.c.id))
                is None
            ):
                return NotFound()
            operation = "deleted"
            row = {"id": identifier, **_NO_WAKE}
        else:
            current = (
                (await connection.execute(select(work).where(target).with_for_update()))
                .mappings()
                .one_or_none()
            )
            if isinstance(arguments, WorkCreateInput):
                if current is not None:
                    raise ActionPersistenceDefect(
                        "creating work already exists without a receipt"
                    )
                operation = "created"
                row = {"id": identifier, "created_at": now}
                statement = insert(work).values(**row)
            else:
                if current is None:
                    return NotFound()
                operation = "updated"
                row = dict(current)
                statement = update(work).where(target)
            state = current["state"] if current is not None else None
            fields = _changes(arguments, state, action, self._owner_zone)
            if isinstance(fields, InvalidSchedule):
                return fields
            if fields.get("state", state) == "next_up":
                occupied = await connection.scalar(
                    select(func.count())
                    .select_from(work)
                    .where(work.c.state == "next_up", work.c.id != identifier)
                )
                if (occupied or 0) >= 3:
                    return NextUpFull()
            fields["updated_at"] = now
            row.update(fields)
            _record(WorkRecord, row)
            await connection.execute(statement.values(**fields))
        return _record(
            WorkMutationSuccess, dict(row, operation=operation, recorded_at=now)
        )

    async def next_due_at(self, as_of: datetime) -> datetime | None:
        """Next unpaused deadline; publication rechecks eligibility under its lock."""
        async with self._database.begin() as connection:
            wake_at, until = (
                await connection.execute(
                    select(func.min(work.c.wake_at), func.min(work.c.wake_until)).where(
                        work.c.wake_at.is_not(None),
                        latest_control(self._conversation_id)
                        .scalar_subquery()
                        .is_distinct_from("pause"),
                    )
                )
            ).one()
        if wake_at is None or until is None or until == date.max:
            return wake_at
        if until < as_of.astimezone(self._owner_zone).date():
            return as_of
        midnight = until + timedelta(days=1)
        expires = resolve_civil(midnight, time.min, self._owner_zone)
        if expires < as_of:
            # The clock crossed midnight, then rolled back into the allowed date.
            expires = resolve_civil(midnight, time.min, self._owner_zone, fold=1)
        return min(wake_at, expires)

    async def recompute_calendar_wakes(self) -> None:
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            rows = await connection.execute(
                select(work.c.id, work.c.repeat, work.c.wake_local_date, work.c.wake_at)
                .where(work.c.wake_local_date.is_not(None))
                .order_by(work.c.id)
                .with_for_update()
            )
            for work_id, repeat, local_date, wake_at in rows:
                rule = _REPEAT.validate_python(repeat)
                if isinstance(rule, IntervalRule):
                    raise ValueError("interval work has a civil cursor")
                resolved = resolve_occurrence(rule, local_date)
                if wake_at.astimezone(UTC) != resolved:
                    await connection.execute(
                        update(work)
                        .where(work.c.id == work_id)
                        .values(wake_at=resolved)
                    )

    async def publish_due(self, as_of: datetime) -> UUID | None:
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("work publication clock must be timezone-aware")
        as_of = as_of.astimezone(UTC)
        owner_date = as_of.astimezone(self._owner_zone).date()
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            if (
                await connection.scalar(latest_control(self._conversation_id))
                == "pause"
            ):
                return None
            row = (
                (
                    await connection.execute(
                        select(work)
                        .where(
                            or_(work.c.wake_at <= as_of, work.c.wake_until < owner_date)
                        )
                        .order_by(work.c.wake_at, work.c.id)
                        .limit(1)
                        .with_for_update()
                    )
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                return None
            record = _record(WorkRecord, row)
            if record.wake_until is not None and owner_date > record.wake_until:
                await connection.execute(
                    update(work).where(work.c.id == row["id"]).values(**_NO_WAKE)
                )
                return None
            if record.state in {"done", "cancelled"} or row["wake_id"] is None:
                raise ValueError("inactive work has a persisted schedule")
            window = due_window(
                record.repeat, row["wake_at"], row["wake_local_date"], as_of
            )
            if window is None:
                raise ValueError("due work has no due occurrence")
            if (
                record.wake_until is not None
                and window.next_wake_at is not None
                and window.next_wake_at.astimezone(self._owner_zone).date()
                > record.wake_until
            ):
                window = replace(window, next_wake_at=None, next_local_date=None)
            identity = (
                "date:" + window.scheduled_local_date.isoformat()
                if window.scheduled_local_date is not None
                else "instant:"
                + window.scheduled_for.astimezone(UTC)
                .isoformat(timespec="microseconds")
                .replace("+00:00", "Z")
            )
            body = {
                "record": record.model_dump(mode="json"),
                "scheduled_for": window.scheduled_for.isoformat(),
                "scheduled_local_date": None
                if window.scheduled_local_date is None
                else window.scheduled_local_date.isoformat(),
                "skipped_count": window.skipped_count,
                "next_wake_at": None
                if window.next_wake_at is None
                else window.next_wake_at.isoformat(),
            }
            appended = await append_waking_input(
                connection,
                role="host",
                text=canonical_json_bytes(body).decode(),
                source="work_wake",
                source_conversation_id=self._conversation_id,
                source_message_id=str(row["wake_id"]) + ":" + identity,
                created_at=window.scheduled_for,
                parent_request_id=None,
            )
            frame = PromptSections(
                (
                    input_batch(
                        (host_input(appended.message),),
                        as_of,
                        render_source_timestamps=True,
                        render_batch_as_of=True,
                    ),
                )
            )
            if len(render_prompt(frame).encode("utf-8")) > 65536:
                raise ValueError("work wake exceeds its complete input frame bound")
            await connection.execute(
                update(work)
                .where(work.c.id == row["id"])
                .values(
                    **_NO_WAKE
                    if window.next_wake_at is None
                    else {
                        "wake_at": window.next_wake_at,
                        "wake_local_date": window.next_local_date,
                    }
                )
            )
            return appended.message.id if appended.inserted else None
