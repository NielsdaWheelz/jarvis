"""Typed query mappings. Migrations own the physical schema and its constraints.

FetchedValue marks values PostgreSQL supplies when a writer omits a column.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    ColumnElement,
    Date,
    DateTime,
    Dialect,
    FetchedValue,
    Integer,
    LargeBinary,
    MetaData,
    Sequence,
    Table,
    Text,
    TypeDecorator,
    case,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

from jarvis.database_config import (
    create_engine as create_engine,
)
from jarvis.database_config import (
    normalize_database_url as normalize_database_url,
)

APPLICATION_SCHEMA_REVISION = "0043"

metadata = MetaData()

message = Table(
    "message",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("role", Text),
    Column("text", Text),
    Column("source", Text),
    Column("source_conversation_id", Text),
    Column("source_message_id", Text),
    Column("route_owner", Text, server_default=FetchedValue()),
    Column("home", JSONB(none_as_null=True)),
    Column("created_at", DateTime(timezone=True), server_default=FetchedValue()),
    Column("processed_at", DateTime(timezone=True)),
    Column("processing_attempts", Integer, server_default=FetchedValue()),
    Column("processing_parked_at", DateTime(timezone=True)),
    Column("native_retry_after", DateTime(timezone=True)),
    Column("memory_admitted", Boolean, server_default=FetchedValue()),
    Column("memory_published", Boolean, nullable=False, server_default=FetchedValue()),
    Column("parent_request_id", UUID(as_uuid=True)),
    Column("request_state", Text),
    Column("wait_reason", Text),
    Column("control_kind", Text),
    Column("control_sequence", Integer),
    Column("control_targets", ARRAY(UUID(as_uuid=True))),
    Column("trace", JSONB, server_default=FetchedValue()),
)

owner_chat_route = Table(
    "owner_chat_route",
    metadata,
    Column("conversation_id", Text, primary_key=True),
    Column("route", Text),
    Column("model", Text),
    Column("effort", Text),
)

agy_session_binding = Table(
    "agy_session_binding",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("conversation_id", Text),
    Column("host_profile", Text),
    Column("cwd", Text),
    Column("native_session_id", Text),
    Column("retired_at", DateTime(timezone=True)),
)

agy_chat_turn = Table(
    "agy_chat_turn",
    metadata,
    Column("app_turn_id", UUID(as_uuid=True), primary_key=True),
    Column("conversation_id", Text),
    Column("binding_id", UUID(as_uuid=True)),
    Column("attempt_id", UUID(as_uuid=True)),
    Column("model", Text),
    Column("effort", Text),
    Column("request_digest", Text),
    Column("state", Text, server_default=FetchedValue()),
    Column("stop_reason", Text),
    Column("result", JSONB(none_as_null=True)),
)

agy_permission_receipt = Table(
    "agy_permission_receipt",
    metadata,
    Column("app_turn_id", UUID(as_uuid=True), primary_key=True),
    Column("permission_id", Text, primary_key=True),
    Column("option_id", Text),
)

control_sequence = Sequence("message_control_sequence", metadata=metadata)

owner_shown = Table(
    "owner_shown",
    metadata,
    Column("message_id", UUID(as_uuid=True), primary_key=True),
    Column("shown_at", DateTime(timezone=True), server_default=FetchedValue()),
    Column("via", Text),
)

workspace_grant_subject = Table(
    "workspace_grant_subject",
    metadata,
    Column("grant_id", UUID(as_uuid=True), primary_key=True),
    Column("subject", Text, nullable=False),
    Column("provenance", Text, nullable=False),
)

action = Table(
    "action",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tool_name", Text),
    Column("arguments", JSONB),
    Column("execution_contract", JSONB),
    Column("status", Text),
    Column("attempts", Integer, server_default=FetchedValue()),
    Column("execute_after", DateTime(timezone=True)),
    Column("origin_message_id", UUID(as_uuid=True)),
    Column("approval_message_id", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), server_default=FetchedValue()),
    Column("decided_at", DateTime(timezone=True)),
    Column("completed_at", DateTime(timezone=True)),
    Column("result", JSONB(none_as_null=True)),
    Column("supersedes_action_id", UUID(as_uuid=True)),
)

home_notice = Table(
    "home_notice",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("kind", Text),
    Column("message_id", UUID(as_uuid=True)),
    Column("action_id", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), server_default=FetchedValue()),
    Column("provider_id", Text),
    Column("provider", Text),
)


nexus_library_command = Table(
    "nexus_library_command",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("created_at", DateTime(timezone=True), server_default=FetchedValue()),
    Column("scope", Text),
    Column("account_id", UUID(as_uuid=True)),
    Column("origin", JSONB),
    Column("request", JSONB),
    Column("envelope", JSONB),
    Column("receipt", JSONB(none_as_null=True)),
)

read_position = Table(
    "read_position",
    metadata,
    Column("position", Text, primary_key=True),
    Column("contract", JSONB),
    Column("state", Text),
    Column("reservation", JSONB(none_as_null=True)),
    Column("result", JSON(none_as_null=True)),
    Column("settlement", JSONB(none_as_null=True)),
    Column("created_at", DateTime(timezone=True), server_default=FetchedValue()),
    Column("updated_at", DateTime(timezone=True), server_default=FetchedValue()),
)

# Read a frozen UUID in its historical PostgreSQL spellings. Opaque records can
# also contain arbitrary JSON, which must not abort another grant's admission.
_workspace_grant_text = func.regexp_replace(
    action.c.execution_contract["workspace"]["grant_id"].as_string(), "^urn:uuid:", ""
)
workspace_action_grant = case(
    (
        func.pg_input_is_valid(_workspace_grant_text, "uuid"),
        _workspace_grant_text.cast(UUID(as_uuid=True)),
    ),
)


native_attempt = Table(
    "native_attempt",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("conversation_id", Text),
    Column("attempt_seq", Integer),
    Column("owner_epoch", Text),
    Column("memory_admitted", Boolean, server_default=FetchedValue()),
    Column("stock_observations_pending", Boolean, server_default=FetchedValue()),
    Column("request_fingerprint", Text),
    Column("request", JSONB),
    Column("native_binding", JSONB(none_as_null=True)),
    Column("submission_evidence", JSONB(none_as_null=True)),
    Column("local_outcome", JSONB(none_as_null=True)),
    Column("terminal", JSONB(none_as_null=True)),
    Column("product_outcome", JSONB(none_as_null=True)),
    Column("created_at", DateTime(timezone=True), server_default=FetchedValue()),
    Column("armed_at", DateTime(timezone=True)),
    Column("fenced_at", DateTime(timezone=True)),
    Column("terminal_at", DateTime(timezone=True)),
    Column("recovery_pending", Boolean, server_default=FetchedValue()),
)
active_native_attempt = native_attempt.c.fenced_at.is_(
    None
) & native_attempt.c.product_outcome.is_(None)
# A published product requires a terminal, and a terminal has a seal time.
native_tool_admission_open = native_attempt.c.fenced_at.is_(
    None
) & native_attempt.c.terminal_at.is_(None)


native_invocation = Table(
    "native_invocation",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("attempt_id", UUID(as_uuid=True)),
    Column("ordinal", Integer),
    Column("native_call_id", Text),
    Column("request_message_id", UUID(as_uuid=True)),
    Column("tool_id", Text),
    Column("proposal_digest", Text),
    Column("proposal", JSONB),
    Column("frozen_contract", JSONB),
    Column("validation", Text),
    Column("validation_error", JSONB(none_as_null=True)),
    Column("read_position", Text),
    Column("action_id", UUID(as_uuid=True)),
    Column("reply_receipt", JSONB(none_as_null=True)),
    Column("reply_recorded_at", DateTime(timezone=True)),
    Column("memory_publish_state", Text, nullable=False, server_default=FetchedValue()),
)

workspace_approval = Table(
    "workspace_approval",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("approval_ref", UUID(as_uuid=True), nullable=False),
    Column("scope", Text, nullable=False),
    Column("invocation_id", UUID(as_uuid=True), nullable=False),
    Column("origin_id", UUID(as_uuid=True)),
    Column("grant_id", UUID(as_uuid=True), nullable=False),
    Column("product", Text, nullable=False),
    Column("operation", Text, nullable=False),
    Column("account", Text, nullable=False),
    Column("target_key", Text, nullable=False),
    Column("request", JSONB(none_as_null=True)),
    Column("choice", Text),
    Column("state", Text, nullable=False),
    Column("result", JSONB(none_as_null=True)),
    Column("binary", LargeBinary),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True)),
)

native_input_delivery = Table(
    "native_input_delivery",
    metadata,
    Column("attempt_id", UUID(as_uuid=True), primary_key=True),
    Column("message_id", UUID(as_uuid=True), primary_key=True),
    Column("ordinal", Integer),
    Column("delivery_id", Text),
    Column("was_waking", Boolean, server_default=FetchedValue()),
    Column("mode", Text),
    Column("state", Text),
    Column("provider_evidence", JSONB(none_as_null=True)),
    Column("created_at", DateTime(timezone=True), server_default=FetchedValue()),
    Column("updated_at", DateTime(timezone=True), server_default=FetchedValue()),
)

# Stock calls need a submitted opening or recorded steer. An interactive request
# records the app's bound input, without claiming a provider turn or its acceptance.
proven_native_delivery = (native_input_delivery.c.state == "recorded") | (
    (native_input_delivery.c.mode == "initial")
    & (native_input_delivery.c.state == "sent")
)


class _WorkInstant(TypeDecorator[datetime]):
    """Return the published UTC instant even at the limits of the session zone."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def column_expression(
        self, column: ColumnElement[datetime]
    ) -> ColumnElement[datetime]:
        return func.timezone("UTC", column, type_=self)

    def process_result_value(
        self, value: datetime | None, dialect: Dialect
    ) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None else None


work_reminder = Table(
    "work_reminder",
    metadata,
    Column("item_id", UUID(as_uuid=True), primary_key=True),
    Column("schedule_id", UUID(as_uuid=True)),
    Column("wake_at", _WorkInstant()),
    Column("repeat", JSONB(none_as_null=True)),
    Column("wake_until", Date),
    Column("wake_local_date", Date),
    Column("zone", Text),
    Column("invalidation", JSONB),
    Column("wording", Text),
)


work_command = Table(
    "work_command",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("envelope", JSONB),
    Column("status", Integer),
    Column("result", JSONB(none_as_null=True)),
)


work_action_plan = Table(
    "work_action_plan",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("plan", JSONB),
)


work_occurrence = Table(
    "work_occurrence",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("schedule_id", UUID(as_uuid=True)),
    Column("item_id", UUID(as_uuid=True)),
    Column("expected_vector", JSONB),
    Column("cursor_at", _WorkInstant()),
    Column("scheduled_for", _WorkInstant()),
    Column("scheduled_local_date", Date),
    Column("identity", Text),
    Column("retry_at", _WorkInstant()),
    Column("retries", Integer, server_default=FetchedValue()),
    Column("disposition", Text),
    Column("request_id", UUID(as_uuid=True)),
    Column("claim", JSONB(none_as_null=True)),
    Column("brief", Text),
)


gmail_usage = Table(
    "gmail_usage",
    metadata,
    Column("project_id", Text, primary_key=True),
    Column("pacific_day", Date),
    Column("units", Integer),
)


mail_editor_operation = Table(
    "mail_editor_operation",
    metadata,
    Column("google_sub", Text, primary_key=True),
    Column("draft_id", Text, primary_key=True),
    Column("generation", BigInteger, server_default=FetchedValue()),
    Column("operation_id", UUID(as_uuid=True)),
    Column("kind", Text),
    Column("request_digest", Text),
    Column("base_revision", Text),
    Column("desired_digest", Text),
    Column("state", Text),
    Column("provider_result", JSONB(none_as_null=True)),
    Column("send_review", JSONB(none_as_null=True)),
    Column("updated_at", DateTime(timezone=True), server_default=FetchedValue()),
)


# Gmail progress is independent of conversation history and stores no provider content.
event_cursor = Table(
    "event_cursor",
    metadata,
    Column("account_id", Text, primary_key=True),
    Column("enabled", Boolean),
    Column("progress", JSONB),
    Column("next_poll_at", DateTime(timezone=True)),
    Column("last_success_at", DateTime(timezone=True)),
    Column("error", JSONB(none_as_null=True)),
)


attachment = Table(
    "attachment",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source", JSONB),
    Column("origin_message_id", UUID(as_uuid=True)),
    Column("capture_action_id", UUID(as_uuid=True)),
    Column("filename", Text),
    Column("media_type", Text),
    Column("advertised_size", BigInteger),
    Column("size_bytes", BigInteger),
    Column("sha256", Text),
    Column("state", Text),
    Column("prior_put_entered_at", DateTime(timezone=True)),
    Column("stored_at", DateTime(timezone=True)),
    Column("deleted_at", DateTime(timezone=True)),
    Column("delete_action_id", UUID(as_uuid=True)),
    Column("drive_subject", Text),
    Column("drive_file_id", Text),
    Column("filing_action_id", UUID(as_uuid=True)),
    Column("verified_at", DateTime(timezone=True)),
    Column("disposition", Text),
    Column("error", Text),
    Column("created_at", DateTime(timezone=True)),
)
