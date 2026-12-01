"""Keep exact owner decisions across turns and process restarts."""

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE mail_editor_operation ADD COLUMN send_review jsonb")
    op.execute("""
        CREATE TABLE workspace_approval (
            id uuid PRIMARY KEY,
            scope text NOT NULL,
            invocation_id uuid NOT NULL,
            origin_id uuid REFERENCES message(id),
            grant_id uuid NOT NULL,
            product text NOT NULL,
            operation text NOT NULL,
            account text NOT NULL,
            target_key text NOT NULL,
            request jsonb,
            choice text,
            state text NOT NULL,
            result jsonb,
            "binary" bytea,
            created_at timestamptz NOT NULL,
            finished_at timestamptz,
            CHECK (
                (state IN ('offered','approved','sending') AND request IS NOT NULL
                    AND finished_at IS NULL AND result IS NULL)
                OR
                (state = 'finished' AND request IS NULL
                    AND finished_at IS NOT NULL AND result IS NOT NULL)
            ),
            CHECK (state NOT IN ('approved','sending') OR choice IS NOT NULL)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX workspace_approval_open_call
        ON workspace_approval (scope, invocation_id, product, operation, target_key)
        WHERE finished_at IS NULL
    """)
    op.execute("""
        CREATE INDEX workspace_approval_invocation
        ON workspace_approval (scope, invocation_id, created_at)
    """)
    op.execute("GRANT SELECT, INSERT ON workspace_approval TO jarvis_runtime")
    op.execute("""
        GRANT UPDATE (choice, state, result, "binary", request, finished_at)
        ON workspace_approval TO jarvis_runtime
    """)
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'jarvis_backup') THEN
                GRANT SELECT ON public.workspace_approval TO jarvis_backup;
            END IF;
        END $$
    """)


def downgrade() -> None:
    op.drop_table("workspace_approval")
    op.drop_column("mail_editor_operation", "send_review")
