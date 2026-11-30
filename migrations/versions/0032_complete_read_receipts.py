"""Require the terminal read result and budget settlement to be recorded together."""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE read_position
            DROP CONSTRAINT ck_read_position_completion,
            ADD CONSTRAINT ck_read_position_completion CHECK (
                CASE WHEN state = 'completed' THEN
                    (json_typeof(result) = 'object'
                     AND jsonb_typeof(settlement) = 'object') IS TRUE
                ELSE result IS NULL AND settlement IS NULL END
            )
    """)


def downgrade() -> None:
    raise RuntimeError("read receipts require forward repair")
