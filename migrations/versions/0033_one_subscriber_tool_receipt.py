"""Keep one invocation and wire receipt per subscriber tool call."""

import json

from alembic import op
from llm_tools import canonical_json_bytes
from sqlalchemy import text

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("LOCK TABLE agy_tool_call IN ACCESS EXCLUSIVE MODE")
    calls = text("""
        SELECT m.bridge_id, m.rpc_id, i.native_call_id,
            i.attempt_id = t.attempt_id
            AND a.conversation_id = t.conversation_id
            AND a.request->>'schema_version' = 'jarvis-interactive-request.v1'
            AND a.request->>'input_id' = m.app_turn_id::text
            AND i.proposal_digest = m.argument_digest
            AND (m.receipt IS NULL OR (
                jsonb_typeof(i.reply_receipt->'wire_text') = 'string'
                AND jsonb_typeof(i.reply_receipt->'success') = 'boolean'
                AND m.receipt = jsonb_build_object(
                    'content', jsonb_build_array(jsonb_build_object(
                        'type', 'text', 'text', i.reply_receipt->'wire_text')),
                    'isError', NOT (i.reply_receipt->>'success')::boolean)
            )) AS represented
        FROM agy_tool_call m
        LEFT JOIN agy_chat_turn t ON t.app_turn_id = m.app_turn_id
        LEFT JOIN native_invocation i ON i.id = m.app_invocation
        LEFT JOIN native_attempt a ON a.id = i.attempt_id
    """)
    with connection.execute(calls.execution_options(yield_per=256)) as rows:
        for bridge, encoded_id, call_id, represented in rows:
            rpc_id = json.loads(encoded_id)
            if (
                not represented
                or type(rpc_id) not in (int, str)
                or canonical_json_bytes(rpc_id).decode() != encoded_id
                or canonical_json_bytes([bridge, rpc_id]).decode() != call_id
            ):
                raise RuntimeError(
                    "subscriber tool evidence differs from its invocation"
                )
    # The old relay reserved a second row before entering the tool. Keep its
    # absence observable after the stopped source dump ages out.
    if connection.scalar(
        text("""
        SELECT EXISTS (
            SELECT FROM native_attempt a JOIN agy_chat_turn t ON a.id = t.attempt_id
            WHERE a.local_outcome ? 'subscriber_calls_without_reservation'
        )
    """)
    ):
        raise RuntimeError("subscriber reservation evidence already exists")
    op.execute("""
        UPDATE native_attempt a SET local_outcome =
            COALESCE(a.local_outcome,
                '{"terminal": null, "control_receipts": {}, "fence_reason": null}')
            || jsonb_build_object('subscriber_calls_without_reservation', gaps.ids)
        FROM (
            SELECT i.attempt_id, jsonb_agg(i.id ORDER BY i.ordinal) AS ids
            FROM native_invocation i
            WHERE EXISTS (SELECT FROM agy_chat_turn t WHERE t.attempt_id = i.attempt_id)
            AND NOT EXISTS (SELECT FROM agy_tool_call m WHERE m.app_invocation = i.id)
            GROUP BY i.attempt_id
        ) gaps WHERE gaps.attempt_id = a.id
    """)
    op.drop_table("agy_tool_call")


def downgrade() -> None:
    raise RuntimeError("subscriber tool receipts require forward repair")
