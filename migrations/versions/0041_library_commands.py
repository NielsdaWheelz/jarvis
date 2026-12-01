"""Pin the originating API gesture and exact Nexus library command before contact."""

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE nexus_library_command (
            id uuid PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT now(),
            scope text NOT NULL,
            account_id uuid NOT NULL,
            origin jsonb NOT NULL,
            request jsonb NOT NULL,
            envelope jsonb NOT NULL,
            receipt jsonb
        );
        GRANT SELECT, INSERT, UPDATE ON nexus_library_command TO jarvis_runtime;
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'jarvis_backup') THEN
                GRANT SELECT ON public.nexus_library_command TO jarvis_backup;
            END IF;
        END $$;
    """)


def downgrade() -> None:
    raise RuntimeError("restore the paired pre-cutover backups")
