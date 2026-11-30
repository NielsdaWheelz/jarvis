"""Index the child side of the causal message tree."""

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE INDEX ix_message_parent_request_id ON message (parent_request_id)
        WHERE parent_request_id IS NOT NULL
    """)


def downgrade() -> None:
    op.drop_index("ix_message_parent_request_id", table_name="message")
