"""Fixed library routes, registered identities and typed curation contracts."""

from typing import Annotated, Any, Literal, Self

from llm_tools import ToolId
from pydantic import Field, model_validator

from jarvis._model import ClosedModel
from jarvis.action_requests import CanonicalUuid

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
LIBRARY_READ_IDS = frozenset(ToolId(name) for name in READ_ROUTES)

Revision = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")]
LIBRARY_MUTATION_IDS = frozenset(
    map(
        ToolId,
        (
            "nexus.import",
            "nexus.library.place",
            "nexus.library.undo",
            "nexus.library.cite",
        ),
    )
)
LIBRARY_CONTEXT_IDS = frozenset(
    map(ToolId, ("nexus.filing.context", "nexus.import.status"))
)


class LibraryError(Exception):
    def __init__(
        self, status: int, code: str, *, receipt: dict[str, Any] | None = None
    ) -> None:
        super().__init__(code)
        self.status, self.code, self.receipt = status, code, receipt


class ReplySlot(ClosedModel):
    reply_id: CanonicalUuid
    slot: Annotated[int, Field(ge=1, le=32)]


class FilingInput(ClosedModel):
    media_ref: str | None = None
    source: ReplySlot | None = None
    original_command_id: CanonicalUuid | None = None

    @model_validator(mode="after")
    def one_target(self) -> Self:
        if self.media_ref is not None and self.source is not None:
            raise ValueError("supply one media ref or reply slot")
        return self


class Destination(ClosedModel):
    library_id: CanonicalUuid
    name: str
    audience: Literal["only_you", "shared"]
    order_revision: Revision
    included: bool | None
    blocked: Literal["RequiresAdmin", "SystemManaged", "FeedSubscription"] | None
    can_manage: bool


class FilingContext(ClosedModel):
    removal_revision: Revision
    personal_library_id: CanonicalUuid
    destinations: list[Destination]
    undo_eligible: bool | None = None


class PlaceInput(ClosedModel):
    media_ref: str | None = None
    source: ReplySlot | None = None
    library_id: CanonicalUuid
    included: bool
    expected_order_revision: Revision
    expected_removal_revision: Revision | None = None

    @model_validator(mode="after")
    def inclusion_guard(self) -> Self:
        if (self.media_ref is None) == (self.source is None):
            raise ValueError("supply one media ref or reply slot")
        if self.included != (self.expected_removal_revision is not None):
            raise ValueError("require a removal revision for inclusion only")
        return self


class UndoInput(ClosedModel):
    original_command_id: CanonicalUuid


class ImportInput(ClosedModel):
    submission_id: CanonicalUuid | None = None
    url: str | None = None
    library_id: CanonicalUuid | None = None
    expected_removal_revision: Revision

    @model_validator(mode="after")
    def one_source(self) -> Self:
        if (self.submission_id is None) == (self.url is None):
            raise ValueError("supply one submitted attachment or supported source url")
        return self


class StatusInput(ClosedModel):
    import_ref: str
    source_attempt_id: CanonicalUuid | None = None


class ImportStatus(ClosedModel):
    import_ref: str
    media_ref: str | None
    can_read: bool
    text_search_ready: bool
    classification: str
    current_issue: str | None
    placements_json: str | None
    obligations_json: str


class LibraryFailure(ClosedModel):
    type: Literal["NexusLibraryFailure"] = "NexusLibraryFailure"
    status: int
    code: str


class FilingOutcome(ClosedModel):
    result: Literal["inserted", "already_present", "removed", "already_absent"]
    media_ref: str
    library_id: CanonicalUuid
    library_name: str
    undoable_at_commit: bool


class UndoOutcome(ClosedModel):
    result: Literal["undone"]
    original_command_id: CanonicalUuid
    media_ref: str
    library_id: CanonicalUuid
    library_name: str


class ImportOutcome(ClosedModel):
    result: Literal["accepted"]
    import_ref: str
    media_ref: str
    source_attempt_id: CanonicalUuid
    library_id: CanonicalUuid | None


class CiteInput(ClosedModel):
    media_ref: Annotated[str, Field(max_length=128)]
    exact: Annotated[str, Field(min_length=1, max_length=20_000)]
    prefix: Annotated[str | None, Field(max_length=875)] = None
    suffix: Annotated[str | None, Field(max_length=875)] = None


class CiteOutcome(ClosedModel):
    passage_ref: Annotated[str, Field(pattern=r"^passage_anchor:[0-9a-f-]{36}$")]
    exact: Annotated[str, Field(min_length=1)]


class CommandReceipt[Outcome: ClosedModel](ClosedModel):
    command_id: CanonicalUuid
    request_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    operation: Literal["place", "undo_filing", "import_url", "import_file", "cite"]
    state: Literal["committed"]
    outcome: Outcome


LibraryReceipt = CommandReceipt[
    FilingOutcome | UndoOutcome | ImportOutcome | CiteOutcome
]
CitedReceipt = CommandReceipt[CiteOutcome]
FiledReceipt = CommandReceipt[FilingOutcome]
UndoneReceipt = CommandReceipt[UndoOutcome]
ImportedReceipt = CommandReceipt[ImportOutcome]
