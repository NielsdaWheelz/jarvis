"""Identify durable Google approvals across card replacements."""

from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE workspace_approval ADD COLUMN approval_ref uuid")
    op.execute("UPDATE workspace_approval SET approval_ref = id")
    op.execute("""
        ALTER TABLE workspace_approval
            ALTER COLUMN approval_ref SET NOT NULL,
            ADD FOREIGN KEY (approval_ref) REFERENCES workspace_approval(id)
    """)
    op.execute("""
        ALTER TABLE message DROP CONSTRAINT ck_message_wait_reason,
            ADD CONSTRAINT ck_message_wait_reason
                CHECK (wait_reason IS NULL OR wait_reason IN
                    ('approval', 'external_reconciliation', 'owner_input',
                     'configuration', 'workspace_approval'))
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE message DROP CONSTRAINT ck_message_wait_reason,
            ADD CONSTRAINT ck_message_wait_reason
                CHECK (wait_reason IS NULL OR wait_reason IN
                    ('approval', 'external_reconciliation', 'owner_input',
                     'configuration'))
    """)
    op.drop_column("workspace_approval", "approval_ref")
