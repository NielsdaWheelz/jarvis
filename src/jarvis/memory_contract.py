"""Memory v2 JSON on the Jarvis socket."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, JsonValue, WithJsonSchema


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


type ErrorCode = Literal[
    "invalid_input",
    "forbidden",
    "event_too_large",
    "source_conflict",
    "not_found",
    "timeout",
    "unavailable",
]


class MemoryError(Exception):
    def __init__(self, code: ErrorCode) -> None:
        self.code: ErrorCode = code
        super().__init__(code)


class MemoryToolFailure(Closed):
    type: Literal["MemoryFailure"] = "MemoryFailure"
    code: ErrorCode


class ViewInput(Closed): ...


class ZoomInput(Closed):
    topic_id: str | None = None
    episode_id: int | None = None
    offset: int = 0


class SearchInput(Closed):
    sql: str


class OpenInput(Closed):
    ids: tuple[str, ...] | None = None
    event: str | None = None
    episode_id: int | None = None
    around: str | None = None
    offset: int = 0


class NoteReceipt(Closed):
    id: str
    created_at: str
    native_conversation_id: str | None


class Origin(Closed):
    provider: str
    host: str | None
    profile: str | None
    native_id: str | None


class Record(Origin):
    id: str
    conversation_id: str
    sequence: int
    native_event_id: str
    part: int
    part_count: int
    native_digest: str
    turn_id: str | None
    native_parent_id: str | None
    role: str
    kind: str
    text: str
    # llm-tools has no map schema. The HTTP boundary requires a JSON object.
    attributes: Annotated[dict[str, JsonValue], WithJsonSchema({})]
    occurred_at: str | None
    received_at: str


class Preview(Closed):
    event_ref: str
    role: str
    kind: str
    occurred_at: str | None
    received_at: str
    text: str
    native_parent_id: str | None
    secret_omissions: int
    omitted_characters: int
    omitted_bytes: int


class Side(Closed):
    stop: str
    skipped: int
    unsupported_gaps: int


class Window(Origin):
    conversation_id: str
    anchor: Preview
    before: Side
    after: Side
    preceding: tuple[Preview, ...] = ()
    following: tuple[Preview, ...] = ()


class Exchange(Window):
    uncertain_clock: bool


class Topic(Closed):
    topic_id: str
    is_leaf: bool
    title: str
    summary: str
    received_to: str | None
    omitted_bytes: int = 0


class Episode(Closed):
    episode_id: int
    conversation_id: str
    summary: str
    received_to: str
    omitted_bytes: int = 0


class Coverage(Closed):
    compacted_episodes: int
    unepisoded_records: int
    oldest_unepisoded_at: str | None
    unrouted_episodes: int
    oldest_unrouted_at: str | None


class ViewResult(Closed):
    notice: str
    coverage: Coverage
    topics: tuple[Topic, ...]
    omitted_topics: int
    recent_exchanges: tuple[Exchange, ...]


class Page(Closed):
    notice: str
    offset: int
    next_offset: int | None
    remaining: int


class ZoomResult(Page):
    conversation_id: str | None = None
    children: tuple[Topic, ...] = ()
    episodes: tuple[Episode, ...] = ()
    events: tuple[Preview, ...] = ()
    origin: Origin | None = None


class OpenResult(Page):
    records: tuple[Record, ...] = ()
    window: Window | None = None


class SearchResult(Closed):
    notice: str
    columns: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]
    truncated: bool
