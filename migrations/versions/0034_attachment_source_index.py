"""derive active attachment identity from its stored source."""

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("attachment", "source_key")
    op.execute("""
        CREATE UNIQUE INDEX uq_attachment_active_source
        ON attachment (jarvis_attachment_source_key(source))
        WHERE state <> 'unavailable'
    """)


def downgrade() -> None:
    raise RuntimeError("attachment source identity requires forward repair")
