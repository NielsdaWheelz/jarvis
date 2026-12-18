"""Retire the archive after the standalone memory database has been restored."""

from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DROP TABLE memory_leaf, memory_node, memory_retired_source_record,
            source_record, source_conversation, memory_lane, memory_log,
            memory_summary, memory_state;
        DROP FUNCTION memory_guard_original();
        DROP FUNCTION memory_reject_retired_source();
        DROP FUNCTION jarvis_guard_memory_log();
        DROP FUNCTION jarvis_guard_memory_summary();
        REVOKE USAGE ON SCHEMA public FROM jarvis_memory;
        REVOKE SELECT ON public.alembic_version FROM jarvis_memory;
    """)


def downgrade() -> None:
    raise RuntimeError("restore the pre-migration backup")
