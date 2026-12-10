"""Closed conversation contracts for shared work and Jarvis delivery."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal, Protocol, cast
from uuid import UUID

from llm_tools import (
    DeclaredToolFailure,
    ExecutionContext,
    HandlerSuccess,
    PolicyEpoch,
    PromptDocument,
    ReplayPolicy,
    ToolEffect,
    ToolFamily,
    ToolId,
    ToolLimits,
    ToolResult,
    ToolSpec,
    canonical_json_bytes,
)
from llm_tools.schema import strict_decode
from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    Field,
    field_validator,
    model_validator,
)

from jarvis._model import ClosedModel
from jarvis.action_requests import CanonicalUuid, request_binding, request_spec
from jarvis.nexus_work import WorkKind, WorkRequestError
from jarvis.work_schedule import CalendarDate, RepeatRule, Wake

WORK_STATES = ("doing_now", "blocked", "next_up", "backlog", "done", "cancelled")
ACTIVE_WORK_STATES = WORK_STATES[:4]
WorkState = Literal["doing_now", "blocked", "next_up", "backlog", "done", "cancelled"]


def _title(value: str) -> str:
    if (
        not value.strip()
        or any(character in value for character in "\0\r\n")
        or len(value.encode("utf-8")) > 240
    ):
        raise ValueError("title must be one nonblank line within 240 UTF-8 bytes")
    return value


def _content(value: str) -> str:
    if "\0" in value or len(value.encode("utf-8")) > 8192:
        raise ValueError("content must be UTF-8 text within 8192 bytes")
    return value


def _host_utc(value: datetime) -> datetime:
    if value.utcoffset() != UTC.utcoffset(value):
        raise ValueError("host timestamps must use UTC")
    return value


Title = Annotated[str, AfterValidator(_title)]
Content = Annotated[str, AfterValidator(_content)]
HostUtc = Annotated[AwareDatetime, AfterValidator(_host_utc)]


class WorkWake(Wake):
    wording: Content | None = None


class Placement(ClosedModel):
    page_href: str | None = None
    daily: CalendarDate | None = None

    @model_validator(mode="after")
    def one_destination(self) -> Placement:
        if (self.page_href is None) == (self.daily is None):
            raise ValueError("supply one Nexus page link or daily date")
        return self


class CardInput(ClosedModel):
    question_cite: str | None = None
    answer_text: Annotated[str | None, Field(max_length=20_000)] = None
    answer_cite: str | None = None
    reverse: bool = False

    @model_validator(mode="after")
    def valid_answer(self) -> CardInput:
        if (self.answer_text is None) == (self.answer_cite is None):
            raise ValueError("supply one text or cited answer")
        if self.reverse and self.answer_cite is not None:
            raise ValueError("reverse requires a text answer")
        return self


class WorkCreateInput(ClosedModel):
    title: Title
    content: Content
    kind: WorkKind = "todo"
    state: WorkState = "backlog"
    completed_on: CalendarDate | None = None
    due_date: CalendarDate | None = None
    wake: WorkWake | None = None
    placement: Placement | None = None
    card: CardInput | None = None

    @model_validator(mode="after")
    def validate_lifecycle(self) -> WorkCreateInput:
        if self.kind != "todo" and (
            self.state != "backlog" or self.due_date is not None
        ):
            raise ValueError("only todos have lifecycle and deadline fields")
        if (self.card is not None) != (self.kind == "card"):
            raise ValueError("supply card fields only for cards")
        if self.kind == "card" and self.wake is not None:
            raise ValueError("cards have no Jarvis reminders")
        if self.state != "done" and self.completed_on is not None:
            raise ValueError("only done can have a completion date")
        return self


class TitleChange(ClosedModel):
    field: Literal["title"]
    value: Title


class TextChange(ClosedModel):
    field: Literal["text"]
    text_revision: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    start: Annotated[int, Field(ge=0, strict=True)]
    end: Annotated[int, Field(ge=0, strict=True)]
    replacement: Content


class StateChange(ClosedModel):
    field: Literal["state"]
    value: WorkState
    completed_on: CalendarDate | None

    @model_validator(mode="after")
    def completion_day(self) -> StateChange:
        if self.value != "done" and self.completed_on is not None:
            raise ValueError("only done can have a completion date")
        return self


class DueDateChange(ClosedModel):
    field: Literal["due_date"]
    value: CalendarDate | None


class WakeChange(ClosedModel):
    field: Literal["wake"]
    value: WorkWake | None


type WorkChange = Annotated[
    TitleChange | TextChange | StateChange | DueDateChange | WakeChange,
    Field(discriminator="field"),
]


class WorkUpdateInput(ClosedModel):
    id: CanonicalUuid
    changes: Annotated[list[WorkChange], Field(min_length=1, max_length=5)]

    @field_validator("changes")
    @classmethod
    def unique_changes(cls, value: list[WorkChange]) -> list[WorkChange]:
        names = {change.field for change in value}
        if len(names) != len(value):
            raise ValueError("change fields must be unique")
        if {"title", "text"} <= names:
            raise ValueError(
                "edit a title and a separate passage in distinct operations"
            )
        return value


class WorkGetInput(ClosedModel):
    id: CanonicalUuid
    date: CalendarDate | None = None
    links_cursor: str | None = None


class WorkDeleteInput(ClosedModel):
    id: CanonicalUuid


class WorkCheckInput(ClosedModel):
    id: CanonicalUuid
    date: CalendarDate
    checked: bool


class WorkStopInput(ClosedModel):
    id: CanonicalUuid


class WorkListInput(ClosedModel):
    kind: Literal["todo", "habit"] | None = None
    state: Literal[
        "open", "all", "doing_now", "blocked", "next_up", "backlog", "done", "cancelled"
    ] = "open"
    limit: Annotated[int, Field(strict=True, ge=1, le=100)] = 25
    cursor: str | None = None


class WorkTextInput(ClosedModel):
    id: CanonicalUuid
    cursor: str
    date: CalendarDate | None


class WorkWakeTextInput(ClosedModel):
    request_id: CanonicalUuid
    offset: Annotated[int, Field(strict=True, ge=0)]


class WorkSummary(ClosedModel):
    id: CanonicalUuid
    title: str
    kind: WorkKind
    nexus_href: str
    source_href: str | None
    state: WorkState | None
    due_date: CalendarDate | None
    completed_on: CalendarDate | None
    date: CalendarDate | None
    checked: bool | None


class WorkAtom(ClosedModel):
    offset: int
    type: str
    label: str | None


class WorkLink(ClosedModel):
    kind: Literal["source", "link"]
    label: str
    href: str


class CardAnswer(ClosedModel):
    kind: Literal["note_block", "highlight", "passage_anchor"]
    href: str | None


class WorkRecord(WorkSummary):
    answer: CardAnswer | None = None
    content: str
    text_revision: str
    next_text_cursor: str | None
    atoms: list[WorkAtom]
    links: list[WorkLink]
    next_links_cursor: str | None
    wake_id: CanonicalUuid | None = None
    wake_at: HostUtc | None = None
    repeat: RepeatRule | None = None
    wake_until: CalendarDate | None = None
    wake_zone: str | None = None
    wake_wording: str | None = None


class AppliedChange(ClosedModel):
    operation: str
    fields: list[str]
    state: WorkState | None = None
    completed_on: CalendarDate | None = None
    due_date: CalendarDate | None = None
    date: CalendarDate | None = None
    checked: bool | None = None


class WorkMutationSuccess(ClosedModel):
    id: CanonicalUuid
    operation: Literal["created", "updated", "deleted"]
    recorded_at: HostUtc
    nexus_href: str | None = None
    answer: CardAnswer | None = None
    reverse_card_id: CanonicalUuid | None = None
    changes: list[AppliedChange]
    refusal: str | None = None
    refusal_message: str | None = None
    reminder: Literal["armed", "cancelled", "unchanged", "unconfirmed", "failed"]
    reminder_failure: str | None = None
    wake_id: CanonicalUuid | None = None
    wake_at: HostUtc | None = None
    repeat: RepeatRule | None = None
    wake_until: CalendarDate | None = None
    wake_zone: str | None = None


class WorkGetSuccess(ClosedModel):
    stale: Literal[False] = False
    record: WorkRecord
    as_of: HostUtc
    today: CalendarDate
    timezone: str


class WorkListSuccess(ClosedModel):
    items: list[WorkSummary]
    next_cursor: str | None
    as_of: HostUtc
    today: CalendarDate
    timezone: str


class WorkTextSuccess(ClosedModel):
    text: str
    atoms: list[WorkAtom]
    next_cursor: str | None


class WorkWakeTextSuccess(ClosedModel):
    text: str
    next_offset: int | None


class NotFound(ClosedModel):
    type: Literal["NotFound"] = "NotFound"


class InvalidSchedule(ClosedModel):
    type: Literal["InvalidSchedule"] = "InvalidSchedule"
    code: Literal[
        "not_future_at_admission",
        "inactive",
        "invalid_zone",
        "out_of_range",
        "after_end_date",
    ]


class WorkFailure(ClosedModel):
    type: Literal["WorkFailure"] = "WorkFailure"
    code: str
    message: str | None = None


type WorkError = NotFound | InvalidSchedule | WorkFailure

_WORK_ERROR = cast(type[WorkError], WorkError)
_CREATE_HELP = (
    "title is one line. content contains the remaining item text. if placement "
    "is requested, ask for the exact Nexus page link or use the requested daily "
    "date. a deadline never schedules a wake. a habit has dated checks and may "
    "have a reminder with a separate recurrence and literal delivery wording. "
    "done accepts completed_on=null when the day is unknown. "
    "for a card, title and content are the question. write one fact per card. "
    "cite text held in Nexus with nexus.library.cite and use its passage_ref. "
    "for recitation, quote the preceding line or two, cite the next line as the "
    "answer, and cue the first line with the title. use prefix and suffix for "
    "refrains. use reverse with text answers. if asked to cite a PDF, say the "
    "text is unavailable for citation and make no card that retypes it. "
    "without a placement, cards go on today's page. "
    "confirm each item and reminder effect only from its committed receipt."
)
WORK_CREATE_SPEC = request_spec(
    id=ToolId("work.create"),
    summary="create a todo, habit or review card in Nexus.",
    documentation=PromptDocument(_CREATE_HELP),
    input_type=WorkCreateInput,
    success_type=WorkMutationSuccess,
    error_type=_WORK_ERROR,
    limits=ToolLimits(32_768, 12_288, 4, 22.0),
)
WORK_UPDATE_SPEC = request_spec(
    id=ToolId("work.update"),
    summary="edit a todo, habit or card, or change a todo or habit schedule.",
    documentation=PromptDocument(
        "for a title change use the title field. for a body change get the current "
        "text revision and replace one half-open range measured in Unicode code "
        "points. read every relevant text page and preserve formatting, embeds, "
        "and unrequested text. place relevant facts and canonical absolute links "
        "in the existing text. use the original's exact address, including a page "
        "or source slot when relevant. jarvis messages use /m/<id> and memory "
        "records use /memory/<store>/<id> on the jarvis origin. names, links and "
        "ids do not establish access or evidence. reuse an existing link to the "
        "same target and reread before reapplying a conflicted edit. "
        "done can have an unknown day (completed_on=null). use the source event's "
        "timestamp in the Nexus account timezone for relative days, including a "
        "delayed report. preserve an existing completion date unless correcting it. "
        "reopen to next up unless the owner names another active state. "
        "set completed_on=null. "
        "omitted fields stay unchanged. null clears due_date or the wake. item "
        "and scheduling receipts can succeed separately."
    ),
    input_type=WorkUpdateInput,
    success_type=WorkMutationSuccess,
    error_type=_WORK_ERROR,
    limits=ToolLimits(32_768, 12_288, 5, 26.0),
)
WORK_DELETE_SPEC = request_spec(
    id=ToolId("work.delete"),
    summary="delete the underlying Nexus todo or habit from every page.",
    documentation=PromptDocument(
        "delete everywhere only when requested. the old reminder is cancelled. "
        "original records remain. an unseen offline edit can restore "
        "the note without restoring its old reminder."
    ),
    input_type=WorkDeleteInput,
    success_type=WorkMutationSuccess,
    error_type=_WORK_ERROR,
    limits=ToolLimits(1024, 12_288, 1, 8.0),
)
WORK_CHECK_SPEC = request_spec(
    id=ToolId("work.check"),
    summary="check or clear a habit for one Nexus account date.",
    documentation=PromptDocument(
        "a check leaves any reminder armed. use the Nexus account civil date; "
        "today is available from work.get and work.list."
    ),
    input_type=WorkCheckInput,
    success_type=WorkMutationSuccess,
    error_type=_WORK_ERROR,
    limits=ToolLimits(1024, 12_288, 2, 12.0),
)
WORK_STOP_SPEC = request_spec(
    id=ToolId("work.stop_tracking"),
    summary="stop tracking a habit, retaining writing and dates in Nexus.",
    documentation=PromptDocument(
        "stopping ends live Jarvis access and cancels its reminder. resume in Nexus."
    ),
    input_type=WorkStopInput,
    success_type=WorkMutationSuccess,
    error_type=_WORK_ERROR,
    limits=ToolLimits(1024, 12_288, 1, 8.0),
)
WORK_GET_SPEC = ToolSpec[WorkGetInput, WorkGetSuccess, WorkError](
    id=ToolId("work.get"),
    summary="observe one item's current text, lifecycle or dated check, and reminder.",
    documentation=PromptDocument(
        "date defaults to the current Nexus account day. continue long text via "
        "work.text and next_text_cursor. continue links with next_links_cursor and the "
        "same item and date. report a reminder only if present in this "
        "fresh read. an unavailable item is not evidence that work was completed."
    ),
    input_type=WorkGetInput,
    success_type=WorkGetSuccess,
    error_type=_WORK_ERROR,
    effect=ToolEffect.Read,
    limits=ToolLimits(1024, 65_536, 1, 8.0),
)
WORK_LIST_SPEC = ToolSpec[WorkListInput, WorkListSuccess, WorkError](
    id=ToolId("work.list"),
    summary="observe a page of shared work, including today's habits.",
    documentation=PromptDocument(
        "state=open lists open todos and enabled habits. state=all includes "
        "completed and cancelled todos. continue with next_cursor using the "
        "same filters. restart on a revision conflict."
    ),
    input_type=WorkListInput,
    success_type=WorkListSuccess,
    error_type=_WORK_ERROR,
    effect=ToolEffect.Read,
    limits=ToolLimits(4096, 262_144, 1, 8.0),
)
WORK_TEXT_SPEC = ToolSpec[WorkTextInput, WorkTextSuccess, WorkError](
    id=ToolId("work.text"),
    summary="read a continuation of the current Nexus item's own text.",
    documentation=PromptDocument(
        "pass the text cursor, same item id, and the date used in work.get."
    ),
    input_type=WorkTextInput,
    success_type=WorkTextSuccess,
    error_type=_WORK_ERROR,
    effect=ToolEffect.Read,
    limits=ToolLimits(4096, 65_536, 1, 8.0),
)
WORK_WAKE_TEXT_SPEC = ToolSpec[WorkWakeTextInput, WorkWakeTextSuccess, WorkError](
    id=ToolId("work.wake_text"),
    summary="read a long reminder's immutable instructions.",
    documentation=PromptDocument(
        "pass its host input id as request_id. start at offset 0 and follow "
        "next_offset to the end before any dependent external action. for "
        "conditional habit delivery use work.get for the date given by the "
        "wake and wording, then decide whether to speak. if instructions cannot "
        "be read, report the limitation."
    ),
    input_type=WorkWakeTextInput,
    success_type=WorkWakeTextSuccess,
    error_type=_WORK_ERROR,
    effect=ToolEffect.Read,
    limits=ToolLimits(1024, 65_536, 0, 5.0),
)
WORK_WRITES = (
    WORK_CREATE_SPEC,
    WORK_UPDATE_SPEC,
    WORK_DELETE_SPEC,
    WORK_CHECK_SPEC,
    WORK_STOP_SPEC,
)
WORK_READS = (WORK_GET_SPEC, WORK_LIST_SPEC, WORK_TEXT_SPEC, WORK_WAKE_TEXT_SPEC)
WORK_SPECS = WORK_WRITES + WORK_READS
WORK_MUTATION_IDS = frozenset(spec.id for spec in WORK_WRITES)
WORK_READ_IDS = frozenset(spec.id for spec in WORK_READS)


class WorkToolStore(Protocol):
    async def get(
        self,
        work_id: UUID,
        day: CalendarDate | None = None,
        *,
        cursor: str | None = None,
    ) -> WorkGetSuccess: ...
    async def list(self, value: WorkListInput) -> WorkListSuccess: ...
    async def text(self, value: WorkTextInput) -> WorkTextSuccess: ...
    async def wake_text(self, value: WorkWakeTextInput) -> WorkWakeTextSuccess: ...
    async def mutate(
        self, action_id: UUID, tool_id: ToolId, arguments: BaseModel
    ) -> tuple[ToolResult, int]: ...


def validate_work_result(tool_id: ToolId, result: ToolResult) -> BaseModel:
    spec = next(spec for spec in WORK_SPECS if spec.id == tool_id)
    if result["type"] == "Success" and set(result) == {"type", "value"}:
        decoded = strict_decode(spec.success_type, spec.success_schema, result["value"])
    elif result["type"] == "Failure" and set(result) == {"type", "error"}:
        if spec.declared_error_schema is None:
            raise RuntimeError("work errors require a declared schema")
        decoded = strict_decode(
            spec.error_type, spec.declared_error_schema, result["error"]
        )
    else:
        raise RuntimeError("invalid work result envelope")
    if len(canonical_json_bytes(result)) > spec.limits.max_output_bytes:
        raise RuntimeError("work result exceeds its declared bound")
    return decoded


def work_family(store: WorkToolStore) -> ToolFamily:
    async def execute(
        value: BaseModel, context: ExecutionContext
    ) -> HandlerSuccess[Any]:
        try:
            if isinstance(value, WorkGetInput):
                return HandlerSuccess(
                    await store.get(
                        UUID(value.id), value.date, cursor=value.links_cursor
                    ),
                    1,
                )
            if isinstance(value, WorkListInput):
                return HandlerSuccess(await store.list(value), 1)
            if isinstance(value, WorkTextInput):
                return HandlerSuccess(await store.text(value), 1)
            if isinstance(value, WorkWakeTextInput):
                return HandlerSuccess(await store.wake_text(value), 0)
        except WorkRequestError as exc:
            error = (
                NotFound()
                if exc.status == 404
                else WorkFailure(code=exc.code, message=exc.message)
            )
            raise DeclaredToolFailure(
                error, actual_attempts=0 if isinstance(value, WorkWakeTextInput) else 1
            ) from exc
        if context.effect_id is None or context.position != context.effect_id:
            raise RuntimeError("work position and effect must equal the action id")
        tool_id = context.grant.id
        result, attempts = await store.mutate(
            UUID(str(context.effect_id)), tool_id, value
        )
        decoded = validate_work_result(tool_id, result)
        if result["type"] == "Failure":
            raise DeclaredToolFailure(decoded, actual_attempts=attempts)
        return HandlerSuccess(decoded, actual_attempts=attempts)

    return ToolFamily(
        "work",
        WORK_SPECS,
        tuple(
            request_binding(
                handler=execute,
                spec=spec,
                replay_policy=ReplayPolicy.ReDispatchable,
                implementation_revision="jarvis-"
                + str(spec.id).replace(".", "-")
                + "-v4",
                policy_epoch=PolicyEpoch("jarvis-work-v3"),
                policy_inputs={
                    "authority": "delivered-live-request",
                    "durability": "exact-nexus-command-then-local-receipt",
                    "clock": "host-utc-admission-time-schedule-validation",
                },
            )
            for spec in WORK_SPECS
        ),
    )
