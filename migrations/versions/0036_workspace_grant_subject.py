"""Keep the immutable account identification of a workspace grant."""

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE workspace_grant_subject (
            grant_id uuid PRIMARY KEY,
            subject text NOT NULL CHECK (octet_length(subject) BETWEEN 1 AND 255),
            provenance text NOT NULL
                CHECK (provenance IN ('enrollment', 'original', 'operator'))
        )
    """)
    op.execute("GRANT SELECT, INSERT ON workspace_grant_subject TO jarvis_runtime")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'jarvis_backup') THEN
                GRANT SELECT ON public.workspace_grant_subject TO jarvis_backup;
            END IF;
        END $$
    """)


def downgrade() -> None:
    raise RuntimeError("workspace grant identification requires source-pinned recovery")
