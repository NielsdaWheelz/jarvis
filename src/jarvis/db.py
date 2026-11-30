"""Runtime query mappings and table inventory. Migrations own the physical schema."""

from __future__ import annotations

from typing import cast

from pgvector.sqlalchemy import VECTOR  # pyright: ignore[reportMissingTypeStubs]
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Sequence,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.types import TypeEngine
from universal_memory.policy import (
    EMBEDDING_DIMENSIONS,
    READ_POOL_SIZE,
)
from universal_memory.schema import MEMORY_TABLES

from jarvis.database_config import (
    create_engine as create_engine,
)
from jarvis.database_config import (
    normalize_database_url as normalize_database_url,
)

ASSISTANT_MEMORY_READS = 1
SERVICE_MEMORY_READS = READ_POOL_SIZE - ASSISTANT_MEMORY_READS

NAMING_CONVENTION = {
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
}

APPLICATION_SCHEMA_REVISION = "0032"

metadata = MetaData(naming_convention=NAMING_CONVENTION)
vector_1536 = cast(TypeEngine[object], VECTOR(EMBEDDING_DIMENSIONS))

message = Table(
    "message",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("role", Text, nullable=False),
    Column("text", Text, nullable=False),
    Column("source", Text, nullable=False),
    Column("source_conversation_id", Text, nullable=False),
    Column("source_message_id", Text),
    Column("route_owner", Text, nullable=False, server_default=text("'main'")),
    Column("home", JSONB(none_as_null=True)),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column("processed_at", DateTime(timezone=True)),
    Column(
        "processing_attempts",
        Integer,
        nullable=False,
        server_default=text("0"),
    ),
    Column("processing_parked_at", DateTime(timezone=True)),
    Column("native_retry_after", DateTime(timezone=True)),
    Column("memory_admitted", Boolean, nullable=False, server_default=text("false")),
    Column(
        "parent_request_id",
        UUID(as_uuid=True),
        ForeignKey("message.id", ondelete="RESTRICT"),
    ),
    Column("request_state", Text),
    Column("wait_reason", Text),
    Column("control_kind", Text),
    Column("control_sequence", Integer),
    Column("control_targets", ARRAY(UUID(as_uuid=True))),
    Column(
        "trace",
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    ),
)

owner_chat_route = Table(
    "owner_chat_route",
    metadata,
    Column("conversation_id", Text, primary_key=True),
    Column("route", Text, nullable=False),
    Column("model", Text),
    Column("effort", Text),
)

agy_session_binding = Table(
    "agy_session_binding",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("conversation_id", Text, nullable=False),
    Column("host_profile", Text, nullable=False),
    Column("cwd", Text, nullable=False),
    Column("native_session_id", Text, nullable=False),
    Column("retired_at", DateTime(timezone=True)),
)

agy_chat_turn = Table(
    "agy_chat_turn",
    metadata,
    Column(
        "app_turn_id", UUID(as_uuid=True), ForeignKey("message.id"), primary_key=True
    ),
    Column("conversation_id", Text, nullable=False),
    Column("binding_id", UUID(as_uuid=True), ForeignKey("agy_session_binding.id")),
    Column("attempt_id", UUID(as_uuid=True), ForeignKey("native_attempt.id")),
    Column("model", Text, nullable=False),
    Column("effort", Text, nullable=False),
    Column("request_digest", Text, nullable=False),
    Column("state", Text, nullable=False, server_default=text("'queued'")),
    Column("stop_reason", Text),
    Column("result", JSONB(none_as_null=True)),
)

agy_tool_call = Table(
    "agy_tool_call",
    metadata,
    Column(
        "app_turn_id",
        UUID(as_uuid=True),
        ForeignKey("agy_chat_turn.app_turn_id"),
        primary_key=True,
    ),
    Column("bridge_id", Text, primary_key=True),
    Column("rpc_id", Text, primary_key=True),
    Column("argument_digest", Text, nullable=False),
    Column("app_invocation", UUID(as_uuid=True), nullable=False),
    Column("receipt", JSONB(none_as_null=True)),
)

agy_permission_receipt = Table(
    "agy_permission_receipt",
    metadata,
    Column(
        "app_turn_id",
        UUID(as_uuid=True),
        ForeignKey("agy_chat_turn.app_turn_id"),
        primary_key=True,
    ),
    Column("permission_id", Text, primary_key=True),
    Column("option_id", Text, nullable=False),
)

control_sequence = Sequence("message_control_sequence", metadata=metadata)

owner_shown = Table(
    "owner_shown",
    metadata,
    Column(
        "message_id", UUID(as_uuid=True), ForeignKey("message.id"), primary_key=True
    ),
    Column(
        "shown_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column("via", Text, nullable=False),
)

memory_log = Table(
    "memory_log",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("text", Text, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column("embedding", vector_1536),
    Column("agent_submission", JSONB(none_as_null=True)),
    Column("synthesis", JSONB(none_as_null=True)),
)


memory_summary = Table(
    "memory_summary",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("text", Text, nullable=False),
    Column("source_memory_ids", ARRAY(UUID(as_uuid=True)), nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column("embedding", vector_1536),
)


action = Table(
    "action",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tool_name", Text, nullable=False),
    Column("arguments", JSONB, nullable=False),
    Column("execution_contract", JSONB, nullable=False),
    Column("status", Text, nullable=False),
    Column("attempts", Integer, nullable=False, server_default=text("0")),
    Column("execute_after", DateTime(timezone=True)),
    Column(
        "origin_message_id",
        UUID(as_uuid=True),
        ForeignKey("message.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column(
        "approval_message_id",
        UUID(as_uuid=True),
        ForeignKey("message.id", ondelete="RESTRICT"),
    ),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column("decided_at", DateTime(timezone=True)),
    Column("completed_at", DateTime(timezone=True)),
    Column("result", JSONB(none_as_null=True)),
    Column(
        "supersedes_action_id",
        UUID(as_uuid=True),
        ForeignKey("action.id", ondelete="RESTRICT"),
    ),
)

home_notice = Table(
    "home_notice",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("kind", Text, nullable=False),
    Column("message_id", UUID(as_uuid=True), ForeignKey("message.id")),
    Column("action_id", UUID(as_uuid=True), ForeignKey("action.id")),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column("provider_id", Text),
    Column("provider", Text),
)


workspace_block = Table(
    "workspace_block",
    metadata,
    Column("id", UUID(as_uuid=True), ForeignKey("message.id"), primary_key=True),
    Column("origin_kind", Text, nullable=False),
    Column("origin_id", UUID(as_uuid=True), nullable=False),
    Column("product", Text, nullable=False),
    Column("operation", Text, nullable=False),
    Column("target_key", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("remedy", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("grant_id", UUID(as_uuid=True)),
    Column("operation_ref", JSONB(none_as_null=True), nullable=False),
    Column("verified_receipt", JSONB(none_as_null=True)),
    Column("revision", BigInteger, nullable=False, server_default=text("1")),
    Column("retry_at", DateTime(timezone=True)),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("notice_anchor", UUID(as_uuid=True), ForeignKey("message.id")),
)


model_decision = Table(
    "model_decision",
    metadata,
    Column("decision_id", Text, primary_key=True),
    Column("scope_key", Text, nullable=False),
    Column("thread_id", Text),
    Column(
        "first_input_id",
        UUID(as_uuid=True),
        ForeignKey("message.id", ondelete="RESTRICT"),
    ),
    Column("ordinal", Integer, nullable=False),
    Column("request_fingerprint", Text, nullable=False),
    Column("request", JSONB, nullable=False),
    Column("terminal", JSONB(none_as_null=True)),
    Column("submission", JSONB(none_as_null=True)),
    Column("host_evidence", JSONB(none_as_null=True)),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column("completed_at", DateTime(timezone=True)),
)


read_position = Table(
    "read_position",
    metadata,
    Column("position", Text, primary_key=True),
    Column("contract", JSONB, nullable=False),
    Column("state", Text, nullable=False),
    Column("reservation", JSONB(none_as_null=True)),
    Column("result", JSON(none_as_null=True)),
    Column("settlement", JSONB(none_as_null=True)),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
)

native_attempt = Table(
    "native_attempt",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("conversation_id", Text, nullable=False),
    Column("attempt_seq", Integer, nullable=False),
    Column("owner_epoch", Text, nullable=False),
    Column("memory_admitted", Boolean, nullable=False, server_default=text("false")),
    Column(
        "stock_observations_pending",
        Boolean,
        nullable=False,
        server_default=text("false"),
    ),
    Column("request_fingerprint", Text, nullable=False),
    Column("request", JSONB, nullable=False),
    Column("native_binding", JSONB(none_as_null=True)),
    Column("submission_evidence", JSONB(none_as_null=True)),
    Column("local_outcome", JSONB(none_as_null=True)),
    Column("terminal", JSONB(none_as_null=True)),
    Column("product_outcome", JSONB(none_as_null=True)),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column("armed_at", DateTime(timezone=True), nullable=False),
    Column("fenced_at", DateTime(timezone=True)),
    Column("terminal_at", DateTime(timezone=True)),
    Column("recovery_pending", Boolean, nullable=False, server_default=text("false")),
)
active_native_attempt = native_attempt.c.fenced_at.is_(
    None
) & native_attempt.c.product_outcome.is_(None)


native_invocation = Table(
    "native_invocation",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "attempt_id",
        UUID(as_uuid=True),
        ForeignKey("native_attempt.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("ordinal", Integer, nullable=False),
    Column("native_call_id", Text, nullable=False),
    Column(
        "request_message_id",
        UUID(as_uuid=True),
        ForeignKey("message.id", ondelete="RESTRICT"),
    ),
    Column("tool_id", Text, nullable=False),
    Column("proposal_digest", Text, nullable=False),
    Column("proposal", JSONB, nullable=False),
    Column("frozen_contract", JSONB, nullable=False),
    Column("validation", Text, nullable=False),
    Column("validation_error", JSONB(none_as_null=True)),
    Column(
        "read_position", Text, ForeignKey("read_position.position", ondelete="RESTRICT")
    ),
    Column(
        "action_id", UUID(as_uuid=True), ForeignKey("action.id", ondelete="RESTRICT")
    ),
    Column("reply_receipt", JSONB(none_as_null=True)),
    Column("reply_recorded_at", DateTime(timezone=True)),
)

native_input_delivery = Table(
    "native_input_delivery",
    metadata,
    Column(
        "attempt_id",
        UUID(as_uuid=True),
        ForeignKey("native_attempt.id", ondelete="RESTRICT"),
        primary_key=True,
    ),
    Column(
        "message_id",
        UUID(as_uuid=True),
        ForeignKey("message.id", ondelete="RESTRICT"),
        primary_key=True,
    ),
    Column("ordinal", Integer, nullable=False),
    Column("delivery_id", Text, nullable=False),
    Column("was_waking", Boolean, nullable=False, server_default=text("false")),
    Column("mode", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("provider_evidence", JSONB(none_as_null=True)),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
)

# Stock calls need a submitted opening or recorded steer. An interactive request
# records the app's bound input, without claiming a provider turn or its acceptance.
proven_native_delivery = (native_input_delivery.c.state == "recorded") | (
    (native_input_delivery.c.mode == "initial")
    & (native_input_delivery.c.state == "sent")
)


work = Table(
    "work",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("title", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("content", Text, nullable=False, server_default=text("''")),
    Column("due_date", Date),
    Column("wake_id", UUID(as_uuid=True), ForeignKey("action.id", ondelete="RESTRICT")),
    Column("wake_at", DateTime(timezone=True)),
    Column("repeat", JSONB(none_as_null=True)),
    Column("wake_until", Date),
    Column("wake_local_date", Date),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)


gmail_usage = Table(
    "gmail_usage",
    metadata,
    Column("project_id", Text, primary_key=True),
    Column("pacific_day", Date, nullable=False),
    Column("units", Integer, nullable=False),
)


mail_editor_operation = Table(
    "mail_editor_operation",
    metadata,
    Column("google_sub", Text, primary_key=True),
    Column("draft_id", Text, primary_key=True),
    Column("generation", BigInteger, nullable=False, server_default=text("0")),
    Column("operation_id", UUID(as_uuid=True)),
    Column("kind", Text),
    Column("request_digest", Text),
    Column("base_revision", Text),
    Column("desired_digest", Text),
    Column("state", Text),
    Column("provider_result", JSONB(none_as_null=True)),
    Column(
        "updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
)


# Gmail progress is independent of conversation history and stores no provider content.
event_cursor = Table(
    "event_cursor",
    metadata,
    Column("account_id", Text, primary_key=True),
    Column("enabled", Boolean, nullable=False),
    Column("progress", JSONB, nullable=False),
    Column("next_poll_at", DateTime(timezone=True)),
    Column("last_success_at", DateTime(timezone=True)),
    Column("error", JSONB(none_as_null=True)),
)


attachment = Table(
    "attachment",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source", JSONB, nullable=False),
    Column("source_key", Text, nullable=False),
    Column(
        "origin_message_id",
        UUID(as_uuid=True),
        ForeignKey("message.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column(
        "capture_action_id",
        UUID(as_uuid=True),
        ForeignKey("action.id", ondelete="RESTRICT"),
    ),
    Column("filename", Text),
    Column("media_type", Text),
    Column("advertised_size", BigInteger),
    Column("size_bytes", BigInteger),
    Column("sha256", Text),
    Column("state", Text, nullable=False),
    Column("prior_put_entered_at", DateTime(timezone=True)),
    Column("stored_at", DateTime(timezone=True)),
    Column("deleted_at", DateTime(timezone=True)),
    Column(
        "delete_action_id",
        UUID(as_uuid=True),
        ForeignKey("action.id", ondelete="RESTRICT"),
    ),
    Column("drive_subject", Text),
    Column("drive_file_id", Text),
    Column(
        "filing_action_id",
        UUID(as_uuid=True),
        ForeignKey("action.id", ondelete="RESTRICT"),
    ),
    Column("verified_at", DateTime(timezone=True)),
    Column("disposition", Text),
    Column("error", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


for memory_table in MEMORY_TABLES:
    memory_table.to_metadata(metadata)
