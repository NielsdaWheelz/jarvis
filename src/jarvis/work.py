"""Shared work reads, exact Nexus receipts, and the owner's schedule actions."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any, Literal
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from llm_tools import RecoveryRequired, ToolId, ToolResult
from pydantic import BaseModel
from sqlalchemy import RowMapping, delete, insert, select, update

from jarvis.actions import (
    ActionPersistenceDefect,
    StoredAction,
    complete_local_action,
    local_mutation,
)
from jarvis.db import work_action_plan, work_command, work_occurrence, work_reminder
from jarvis.nexus_work import NexusWork
from jarvis.nexus_work import WorkRequestError as WorkRequestError
from jarvis.ownership import Database, lock_conversation
from jarvis.work_delivery import WorkDelivery, discard_pending
from jarvis.work_schedule import Occurrence, ScheduleError, due_window, first_occurrence
from jarvis.work_tools import (
    ACTIVE_WORK_STATES,
    WORK_STATES,
    AppliedChange,
    DueDateChange,
    InvalidSchedule,
    NotFound,
    StateChange,
    TitleChange,
    WakeChange,
    WorkCheckInput,
    WorkCreateInput,
    WorkDeleteInput,
    WorkFailure,
    WorkGetSuccess,
    WorkListInput,
    WorkListSuccess,
    WorkMutationSuccess,
    WorkRecord,
    WorkStopInput,
    WorkSummary,
    WorkTextInput,
    WorkTextSuccess,
    WorkUpdateInput,
    WorkWake,
    WorkWakeTextInput,
    WorkWakeTextSuccess,
    validate_work_result,
)


class WorkRecoveryRequired(RecoveryRequired):
    """The exact entered command needs readmission after Nexus returns."""


def _failure(error: NotFound | InvalidSchedule | WorkFailure) -> ToolResult:
    return {"type": "Failure", "error": error.model_dump(mode="json")}


def _envelope(
    identifier: UUID, operation: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    return {
        "command_id": str(identifier),
        "operation": operation,
        "arguments": arguments,
    }


def _clock(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "as_of": datetime.fromisoformat(data["as_of"]).astimezone(UTC),
        "today": date.fromisoformat(data["account_day"]),
        "timezone": data["zone"],
    }


def _armed(row: RowMapping | None, current: dict[str, Any]) -> dict[str, Any]:
    if (
        row is None
        or row["invalidation"] != current["wake_invalidation_vv"]
        or not _eligible(current["item"])
    ):
        return {}
    return _schedule_fields(row)


def _eligible(item: dict[str, Any]) -> bool:
    return item["kind"] == "habit" or item["lifecycle"]["state"] in ACTIVE_WORK_STATES


def _schedule_fields(row: RowMapping | dict[str, Any]) -> dict[str, Any]:
    return {
        "wake_id": str(row["schedule_id"]),
        "wake_at": row["wake_at"],
        "repeat": row["repeat"],
        "wake_until": row["wake_until"],
        "wake_zone": row["zone"],
    }


def _wake_fields(
    wake: WorkWake, zone: str, admitted_at: datetime
) -> dict[str, Any] | InvalidSchedule:
    if wake.at <= admitted_at:
        return InvalidSchedule(code="not_future_at_admission")
    try:
        occurrence = Occurrence(wake.at, None)
        if wake.repeat is not None:
            occurrence = first_occurrence(wake.repeat, wake.at)
            due_window(wake.repeat, occurrence.at, occurrence.local_date, occurrence.at)
        if (
            wake.until is not None
            and occurrence.at.astimezone(ZoneInfo(zone)).date() > wake.until
        ):
            return InvalidSchedule(code="after_end_date")
    except ScheduleError as exc:
        return InvalidSchedule(code=exc.code)
    return {
        "wake_at": occurrence.at,
        "wake_local_date": occurrence.local_date,
        "repeat": wake.repeat.model_dump(mode="json")
        if wake.repeat is not None
        else None,
        "wake_until": wake.until,
        "zone": zone,
        "wording": wake.wording,
    }


class WorkStore:
    def __init__(
        self,
        database: Database,
        conversation_id: str,
        nexus: NexusWork,
    ) -> None:
        self._database = database
        self._conversation_id = conversation_id
        self._nexus = nexus
        self._last_index: dict[str, Any] | None = None
        self.notify_changed: Callable[[], None] = lambda: None
        self.delivery = WorkDelivery(database, conversation_id, nexus)

    def _summary(self, item: dict[str, Any]) -> WorkSummary:
        lifecycle = item["lifecycle"]
        source = item.get("source_href")
        return WorkSummary(
            id=item["id"],
            kind=item["kind"],
            title=item["label"],
            nexus_href=self._nexus.href(item["href"]),
            source_href=self._nexus.href(source) if source is not None else None,
            state=None if lifecycle is None else lifecycle["state"],
            completed_on=None if lifecycle is None else lifecycle["completed_on"],
            due_date=item["due_date"],
            date=item["date"],
            checked=item["checked"],
        )

    async def get(self, work_id: UUID, day: date | None = None) -> WorkGetSuccess:
        data = await self._nexus.item(
            work_id, **({"date": day.isoformat()} if day else {})
        )
        async with self._database.connect() as connection:
            row = (
                (
                    await connection.execute(
                        select(work_reminder).where(work_reminder.c.item_id == work_id)
                    )
                )
                .mappings()
                .one_or_none()
            )
        wake = _armed(row, data)
        if wake and row is not None:
            wake["wake_wording"] = row["wording"]
        item = self._summary(data["item"])
        record = WorkRecord(
            **item.model_dump(),
            content=data["text"]["text"],
            text_revision=data["text_revision"],
            next_text_cursor=data["text"]["next_cursor"],
            atoms=data["text"]["atoms"],
            links=data["links"]["items"],
            **wake,
        )
        return WorkGetSuccess(record=record, **_clock(data))

    async def item_available(self, identifier: UUID) -> bool:
        try:
            await self._nexus.item(identifier)
        except WorkRequestError as exc:
            if exc.status == 404:
                return False
            raise
        return True

    async def list(self, value: WorkListInput) -> WorkListSuccess:
        query = {
            key: entry for key, entry in value.model_dump().items() if entry is not None
        }
        data = await self._nexus.request("GET", "/items", query=query)
        return WorkListSuccess(
            items=[self._summary(item) for item in data["items"]],
            next_cursor=data["next_cursor"],
            **_clock(data),
        )

    async def text(self, value: WorkTextInput) -> WorkTextSuccess:
        query = {"cursor": value.cursor}
        if value.date is not None:
            query["date"] = value.date.isoformat()
        data = await self._nexus.item(UUID(value.id), **query)
        return WorkTextSuccess.model_validate(
            {key: data["text"][key] for key in WorkTextSuccess.model_fields}
        )

    async def web_list(self) -> dict[str, Any]:
        try:
            data = await self._nexus.index()
        except WorkRequestError as exc:
            if self._last_index is None:
                raise
            return {
                **self._last_index,
                "stale": True,
                "unavailable_reason": exc.code,
            }
        clock = _clock(data)
        today = clock["today"]
        sections: dict[str, list[dict[str, Any]]] = {
            name: [] for name in ("due", "habits", "next_deadline", *WORK_STATES)
        }
        ties: dict[str, tuple[bool, float, str]] = {}
        records: list[WorkSummary] = []
        for row in data["items"]:
            item = self._summary(row)
            records.append(item)
            updated_at = row["updated_at"] or row["created_at"]
            ties[item.id] = (
                updated_at is None,
                -datetime.fromisoformat(updated_at).timestamp() if updated_at else 0.0,
                item.id,
            )
        todos = sorted(
            (item for item in records if item.kind == "todo"),
            key=lambda item: (
                item.due_date is None,
                item.due_date or date.max,
                WORK_STATES.index(item.state or "backlog"),
                ties[item.id],
            ),
        )
        for item in todos:
            section = item.state or "backlog"
            if item.due_date is not None:
                if item.due_date <= today:
                    section = "due"
                elif not sections["next_deadline"]:
                    section = "next_deadline"
            sections[section].append({**item.model_dump(), "section": section})
        sections["habits"] = [
            {**item.model_dump(), "section": "habits"}
            for item in records
            if item.kind == "habit"
        ]
        items = [item for group in sections.values() for item in group]
        result = {
            **clock,
            "stale": False,
            "offset": 0,
            "total": len(items),
            "backlog_remaining": len(sections["backlog"]),
            "items": items,
        }
        self._last_index = result
        return result

    async def wake_text(self, value: WorkWakeTextInput) -> WorkWakeTextSuccess:
        async with self._database.connect() as connection:
            brief = await connection.scalar(
                select(work_occurrence.c.brief).where(
                    work_occurrence.c.request_id == UUID(value.request_id),
                    work_occurrence.c.disposition == "published",
                )
            )
        if brief is None:
            raise WorkRequestError(404, "wake_text_not_found")
        if value.offset > len(brief):
            raise WorkRequestError(422, "invalid_text_offset")
        chunk = brief[value.offset : value.offset + 2048]
        end = value.offset + len(chunk)
        return WorkWakeTextSuccess(
            text=chunk, next_offset=end if end < len(brief) else None
        )

    async def quick(
        self,
        command_id: UUID,
        operation: Literal["complete", "reopen", "set_check", "undo"],
        item_id: UUID,
        *,
        day: date | None = None,
        checked: bool | None = None,
        original_command_id: UUID | None = None,
    ) -> dict[str, Any]:
        arguments: dict[str, Any] = {"id": str(item_id)}
        match operation:
            case "complete" | "reopen":
                if operation == "complete" and day is None:
                    raise WorkRequestError(422, "completion_day_required")
                arguments["lifecycle"] = {
                    "state": "done" if operation == "complete" else "backlog",
                    "completed_on": day.isoformat()
                    if operation == "complete" and day
                    else None,
                }
                remote_operation = "set_todo"
            case "set_check":
                if day is None or checked is None:
                    raise WorkRequestError(422, "check_date_and_value_required")
                arguments.update(date=day.isoformat(), checked=checked)
                remote_operation = "set_check"
            case "undo":
                if original_command_id is None:
                    raise WorkRequestError(422, "original_command_required")
                arguments["original_command_id"] = str(original_command_id)
                remote_operation = "undo"
        status, result, _ = await self._command(
            _envelope(command_id, remote_operation, arguments)
        )
        if status != 200:
            raise WorkRequestError(status, result["code"], result.get("message"))
        self.notify_changed()
        return result

    async def _command(
        self, envelope: dict[str, Any]
    ) -> tuple[int, dict[str, Any], int]:
        identifier = UUID(envelope["command_id"])
        target = work_command.c.id == identifier
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            previous = (
                (await connection.execute(select(work_command).where(target)))
                .mappings()
                .one_or_none()
            )
            if previous is None:
                await connection.execute(
                    insert(work_command).values(id=identifier, envelope=envelope)
                )
            else:
                if previous["envelope"] != envelope:
                    return 409, {"code": "command_payload_changed"}, 0
                if previous["status"] is not None:
                    return previous["status"], previous["result"], 0
        try:
            result = await self._nexus.command(envelope)
            if (
                result.get("command_id") != str(identifier)
                or result.get("operation") != envelope["operation"]
                or result.get("id") != envelope["arguments"].get("id", str(identifier))
                or not isinstance(result.get("facts"), dict)
            ):
                raise WorkRequestError(503, "invalid_nexus_receipt")
            status = 200
        except WorkRequestError as exc:
            if exc.retryable:
                raise
            status, result = exc.status, {"code": exc.code, "message": exc.message}
        async with self._database.begin() as connection:
            await lock_conversation(connection, self._conversation_id)
            previous = (
                (await connection.execute(select(work_command).where(target)))
                .mappings()
                .one()
            )
            if previous["status"] is None:
                await connection.execute(
                    update(work_command)
                    .where(target)
                    .values(status=status, result=result)
                )
            elif (previous["status"], previous["result"]) != (status, result):
                raise ActionPersistenceDefect("Nexus changed a settled work receipt")
        return status, result, 1

    async def mutate(
        self, action_id: UUID, tool_id: ToolId, arguments: BaseModel
    ) -> tuple[ToolResult, int]:
        encoded = arguments.model_dump(mode="json")
        async with self._database.begin() as connection:
            stored = await local_mutation(
                connection, self._conversation_id, action_id, tool_id, encoded
            )
            if not isinstance(stored, StoredAction):
                return stored, 0
            plan = await connection.scalar(
                select(work_action_plan.c.plan).where(
                    work_action_plan.c.id == action_id
                )
            )

        attempts = 0
        if plan is None:
            try:
                candidate, attempts = await self._plan(stored.id, arguments)
            except WorkRequestError as exc:
                if exc.retryable:
                    raise WorkRecoveryRequired(exc.code) from exc
                failure = _failure(
                    NotFound()
                    if exc.status == 404
                    else WorkFailure(code=exc.code, message=exc.message)
                )
                return await self._settle(stored, encoded, failure), (
                    0 if exc.code == "exact_page_href_required" else 1
                )
            async with self._database.begin() as connection:
                await lock_conversation(connection, self._conversation_id)
                plan = await connection.scalar(
                    select(work_action_plan.c.plan).where(
                        work_action_plan.c.id == action_id
                    )
                )
                if plan is None:
                    await connection.execute(
                        insert(work_action_plan).values(id=action_id, plan=candidate)
                    )
                    plan = candidate

        applied: list[AppliedChange] = []
        refusal = None
        refusal_message = None
        for envelope in plan["commands"]:
            try:
                status, receipt, spent = await self._command(envelope)
            except WorkRequestError as exc:
                raise WorkRecoveryRequired(exc.code) from exc
            attempts += spent
            if status != 200:
                if not applied:
                    error = (
                        NotFound()
                        if status == 404
                        else WorkFailure(
                            code=receipt["code"], message=receipt.get("message")
                        )
                    )
                    return await self._settle(
                        stored, encoded, _failure(error)
                    ), attempts
                refusal = receipt["code"]
                refusal_message = receipt.get("message")
                break
            facts = receipt["facts"]
            lifecycle: dict[str, Any] = facts.get("lifecycle") or {}
            applied.append(
                AppliedChange(
                    operation=receipt["operation"],
                    fields=sorted(facts),
                    state=lifecycle.get("state"),
                    completed_on=lifecycle.get("completed_on"),
                    due_date=facts.get("due_date"),
                    date=facts.get("date"),
                    checked=facts.get("checked"),
                )
            )

        identifier = UUID(plan["item_id"])
        wake = plan["wake"]
        fresh = None
        schedule: str = "unchanged"
        schedule_error = None
        candidate_schedule = None
        # A separate schedule result may fail after the item command committed.
        if wake is not None:
            attempts += 1
            try:
                fresh = await self._nexus.item(identifier)
                if not _eligible(fresh["item"]):
                    raise WorkRequestError(422, "inactive")
                candidate_schedule = _wake_fields(
                    WorkWake.model_validate(wake), fresh["zone"], stored.created_at
                )
                if isinstance(candidate_schedule, InvalidSchedule):
                    raise WorkRequestError(422, candidate_schedule.code)
            except WorkRequestError as exc:
                schedule, schedule_error = "failed", exc.code
                candidate_schedule = None
        elif not plan["clear_wake"] and not any(
            change.operation in ("delete", "stop_tracking") for change in applied
        ):
            attempts += 1
            try:
                fresh = await self._nexus.item(identifier)
            except WorkRequestError:
                schedule = "unconfirmed"

        async with self._database.begin() as connection:
            checked = await local_mutation(
                connection, self._conversation_id, action_id, tool_id, encoded
            )
            if not isinstance(checked, StoredAction):
                return checked, attempts
            target = work_reminder.c.item_id == identifier
            previous = (
                (await connection.execute(select(work_reminder).where(target)))
                .mappings()
                .one_or_none()
            )
            armed = {}
            now = datetime.now(UTC)
            if previous is not None and (
                plan["clear_wake"] or candidate_schedule is not None
            ):
                await discard_pending(connection, previous["schedule_id"], now)
                await connection.execute(delete(work_reminder).where(target))
                if schedule != "failed":
                    schedule = "cancelled"
                previous = None
            if candidate_schedule is not None and fresh is not None:
                row = {
                    "item_id": identifier,
                    "schedule_id": action_id,
                    "invalidation": fresh["wake_invalidation_vv"],
                    **candidate_schedule,
                }
                await connection.execute(insert(work_reminder).values(**row))
                schedule, armed = "armed", _schedule_fields(row)
            elif fresh is not None:
                armed = _armed(previous, fresh)
                if previous is not None and not armed and schedule != "failed":
                    schedule = "cancelled"
            elif plan["operation"] == "deleted" or any(
                change.operation == "stop_tracking" for change in applied
            ):
                if previous is not None:
                    schedule = "cancelled"
            if not applied and schedule == "failed":
                result = _failure(WorkFailure(code=schedule_error or "schedule_failed"))
            else:
                outcome = WorkMutationSuccess(
                    id=str(identifier),
                    operation=plan["operation"],
                    recorded_at=now,
                    changes=applied,
                    refusal=refusal,
                    refusal_message=refusal_message,
                    reminder=schedule,
                    reminder_failure=schedule_error,
                    **armed,
                )
                result = {"type": "Success", "value": outcome.model_dump(mode="json")}
            validate_work_result(tool_id, result)
            await complete_local_action(connection, checked, result, now)
        self.notify_changed()
        return result, attempts

    async def _settle(
        self, stored: StoredAction, arguments: dict[str, Any], result: ToolResult
    ) -> ToolResult:
        async with self._database.begin() as connection:
            checked = await local_mutation(
                connection,
                self._conversation_id,
                stored.id,
                stored.tool_name,
                arguments,
            )
            if not isinstance(checked, StoredAction):
                return checked
            validate_work_result(stored.tool_name, result)
            await complete_local_action(connection, checked, result, datetime.now(UTC))
            return result

    async def _plan(self, action: UUID, value: BaseModel) -> tuple[dict[str, Any], int]:
        attempts = 0
        commands: list[dict[str, Any]] = []
        wake = None
        clear_wake = False
        operation = "updated"
        if isinstance(value, WorkCreateInput):
            identifier, operation = action, "created"
            fields: dict[str, Any] = {
                "kind": value.kind,
                "title": value.title,
                "body": value.content,
            }
            if value.kind == "todo":
                fields["initial_todo_fields"] = {
                    "lifecycle": {
                        "state": value.state,
                        "completed_on": value.completed_on.isoformat()
                        if value.completed_on
                        else None,
                    },
                    "due_date": value.due_date.isoformat() if value.due_date else None,
                }
            if value.placement is not None:
                placement = value.placement
                try:
                    fields["placement"] = (
                        {"page_id": self._nexus.page_id(placement.page_href)}
                        if placement.page_href is not None
                        else {"daily": str(placement.daily)}
                    )
                except ValueError as exc:
                    raise WorkRequestError(422, "exact_page_href_required") from exc
            commands.append(_envelope(action, "create", fields))
            wake = value.wake
        elif isinstance(value, WorkUpdateInput):
            identifier = UUID(value.id)
            fields = {"id": value.id}
            for change in value.changes:
                if isinstance(change, StateChange):
                    completed = change.completed_on
                    fields["lifecycle"] = {
                        "state": change.value,
                        "completed_on": completed.isoformat()
                        if completed is not None
                        else None,
                    }
                elif isinstance(change, DueDateChange):
                    fields["due_date"] = (
                        change.value.isoformat() if change.value else None
                    )
                elif isinstance(change, WakeChange):
                    wake, clear_wake = change.value, change.value is None
                elif isinstance(change, TitleChange):
                    attempts += 1
                    data = await self._nexus.item(identifier)
                    commands.append(
                        _envelope(
                            uuid5(action, "edit_text"),
                            "edit_text",
                            {
                                "id": value.id,
                                "text_revision": data["text_revision"],
                                "start": 0,
                                "end": data["title_end"],
                                "replacement": change.value,
                            },
                        )
                    )
                else:
                    commands.append(
                        _envelope(
                            uuid5(action, "edit_text"),
                            "edit_text",
                            {
                                "id": value.id,
                                **change.model_dump(mode="json", exclude={"field"}),
                            },
                        )
                    )
            if len(fields) > 1:
                commands.append(
                    _envelope(uuid5(action, "set_todo"), "set_todo", fields)
                )
        elif isinstance(value, WorkCheckInput):
            identifier = UUID(value.id)
            commands.append(
                _envelope(action, "set_check", value.model_dump(mode="json"))
            )
        elif isinstance(value, WorkStopInput | WorkDeleteInput):
            identifier = UUID(value.id)
            command = "stop_tracking" if isinstance(value, WorkStopInput) else "delete"
            if command == "delete":
                operation = "deleted"
            commands.append(_envelope(action, command, value.model_dump(mode="json")))
        else:
            raise ActionPersistenceDefect("work mutation has foreign input")
        return {
            "item_id": str(identifier),
            "operation": operation,
            "commands": commands,
            "wake": wake.model_dump(mode="json") if wake is not None else None,
            "clear_wake": clear_wake,
        }, attempts
