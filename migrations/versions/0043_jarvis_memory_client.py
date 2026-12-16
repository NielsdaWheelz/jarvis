"""Move publication progress to Jarvis and revoke its archive access."""

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(r"""
        DO $$ BEGIN
            IF (SELECT count(*) FROM source_conversation WHERE provider = 'jarvis') > 1
            THEN
                RAISE EXCEPTION 'multiple Jarvis archive conversations';
            END IF;
        END $$;

        ALTER TABLE message ADD COLUMN memory_published boolean NOT NULL DEFAULT false;
        ALTER TABLE native_invocation
            ADD COLUMN memory_publish_state text NOT NULL DEFAULT 'pending'
            CHECK (memory_publish_state IN ('pending', 'call', 'reply'));

        UPDATE message AS m SET memory_published = true
        FROM source_record r JOIN source_conversation c ON c.id = r.conversation_id
        WHERE c.provider = 'jarvis' AND r.part = 0
            AND r.native_event_id = 'message:' || m.id;

        UPDATE native_invocation AS i SET memory_publish_state = 'call'
        FROM source_record r JOIN source_conversation c ON c.id = r.conversation_id
        WHERE c.provider = 'jarvis' AND r.part = 0
            AND r.native_event_id = 'invocation:' || i.id || '\:call';

        UPDATE native_invocation AS i SET memory_publish_state = 'reply'
        FROM source_record r JOIN source_conversation c ON c.id = r.conversation_id
        WHERE c.provider = 'jarvis' AND r.part = 0
            AND r.native_event_id = 'invocation:' || i.id || '\:reply';

        GRANT UPDATE (memory_published) ON message TO jarvis_runtime;
        GRANT UPDATE (memory_publish_state) ON native_invocation TO jarvis_runtime;
        REVOKE ALL ON memory_state, memory_lane, source_conversation, source_record,
            memory_log, memory_summary, memory_leaf, memory_node,
            memory_retired_source_record FROM jarvis_runtime;
        REVOKE ALL ON SEQUENCE memory_leaf_position_seq, memory_state_id_seq
            FROM jarvis_runtime
    """)


def downgrade() -> None:
    raise RuntimeError("restore the pre-migration backup")
