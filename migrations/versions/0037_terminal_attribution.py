"""Correct the home byline on historical host-produced replies."""

import logging

from alembic import op
from sqlalchemy import text

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.scalar(
        text("""
        SELECT EXISTS (SELECT FROM agy_chat_turn WHERE state <> 'settled')
            OR EXISTS (SELECT FROM agy_session_binding WHERE retired_at IS NULL)
    """)
    ):
        raise RuntimeError(
            "drain subscriber turns and retire subscriber bindings before cutover"
        )

    # Only the host wrote native_failure. ACP shared native_final with authored
    # answers. Its recorded response id and the publication's claim identify the row.
    unresolved = conn.execute(
        text("""
        WITH candidates AS (
            SELECT m.id AS evidence_id, m.id AS reply_id
            FROM message m WHERE m.role='assistant' AND m.source='native_failure'
            UNION ALL
            SELECT t.app_turn_id, r.id
            FROM agy_chat_turn t
            JOIN message owner ON owner.id=t.app_turn_id
            LEFT JOIN message r ON r.id::text=t.result->>'response_id'
              AND r.role='assistant' AND r.source='native_final'
              AND r.source_conversation_id=t.conversation_id
              AND owner.source_conversation_id=t.conversation_id
              AND owner.role='owner' AND owner.route_owner='antigravity_personal'
              AND r.trace->>'native_attempt_id'
                    =COALESCE(t.attempt_id,t.app_turn_id)::text
            WHERE t.result->>'status' IN ('failed','cancelled','unknown')
              AND t.result->>'response_id' IS NOT NULL
        ), corrected AS (
            UPDATE message m SET home=COALESCE(NULLIF(m.home,'null'), '{}') ||
                                      '{"display_author":"system"}'::jsonb
            FROM candidates c WHERE m.id=c.reply_id
              AND (m.home IS NULL OR jsonb_typeof(m.home) IN ('object','null'))
            RETURNING m.id
        )
        SELECT evidence_id FROM candidates c
        WHERE NOT EXISTS (SELECT FROM corrected WHERE id=c.reply_id)
        ORDER BY evidence_id
    """)
    )
    for evidence_id in unresolved.scalars():
        logging.getLogger("alembic.runtime.migration").warning(
            "unresolved historical failure attribution for %s", evidence_id
        )


def downgrade() -> None:
    raise RuntimeError("restore the source-pinned database for the previous release")
