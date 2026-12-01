"""Move item authority to Nexus and retain Jarvis delivery state."""

from zoneinfo import ZoneInfo

from alembic import op
from sqlalchemy import text

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.execute(text("LOCK TABLE work IN ACCESS EXCLUSIVE MODE"))
    connection.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    zone = None
    if connection.scalar(text("SELECT EXISTS (SELECT 1 FROM work)")):
        config = op.get_context().config
        if config is None:
            raise RuntimeError("stopped cutover requires migration configuration")
        settings = config.attributes
        digest = connection.scalar(
            text("""
            SELECT encode(sha256(convert_to(
                coalesce(jsonb_agg(to_jsonb(w) ORDER BY id), '[]'::jsonb)::text,
                'UTF8')), 'hex')
            FROM work w
        """)
        )
        if settings.get("unified_work_digest") != digest:
            raise RuntimeError("matching stopped Nexus import evidence is required")
        zone = ZoneInfo(settings["unified_work_zone"]).key
    connection.exec_driver_sql(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM action
                WHERE tool_name IN ('work.create', 'work.update', 'work.delete')
                  AND status NOT IN ('succeeded', 'failed', 'uncertain', 'cancelled')
            ) THEN
                RAISE EXCEPTION 'unsettled work actions block the paired cutover';
            END IF;
        END $$;
        CREATE TABLE work_reminder (
            item_id uuid PRIMARY KEY,
            schedule_id uuid NOT NULL UNIQUE,
            wake_at timestamptz NOT NULL,
            repeat jsonb,
            wake_until date,
            wake_local_date date,
            zone text NOT NULL,
            invalidation jsonb NOT NULL,
            wording text,
            CHECK (jsonb_typeof(invalidation) = 'object'),
            CHECK (wake_until IS NULL OR repeat IS NOT NULL),
            CHECK (wake_local_date IS NULL OR repeat IS NOT NULL)
        );
        CREATE INDEX work_reminder_due ON work_reminder(wake_at, item_id);

        CREATE TABLE work_command (
            id uuid PRIMARY KEY,
            envelope jsonb NOT NULL,
            status int,
            result jsonb,
            CHECK ((status IS NULL) = (result IS NULL)),
            CHECK (status IS NULL OR status IN (200, 404, 409, 422))
        );
        CREATE TABLE work_action_plan (
            id uuid PRIMARY KEY REFERENCES action(id),
            plan jsonb NOT NULL
        );
        CREATE TABLE work_occurrence (
            id uuid PRIMARY KEY,
            schedule_id uuid NOT NULL,
            item_id uuid NOT NULL,
            expected_vector jsonb NOT NULL,
            cursor_at timestamptz NOT NULL,
            scheduled_for timestamptz NOT NULL,
            scheduled_local_date date,
            identity text NOT NULL,
            retry_at timestamptz,
            retries int NOT NULL DEFAULT 0,
            disposition text CHECK (disposition IN ('published', 'discarded')),
            request_id uuid UNIQUE REFERENCES message(id),
            claim jsonb,
            brief text,
            CHECK ((disposition IS NOT DISTINCT FROM 'published') =
                   (request_id IS NOT NULL)),
            CHECK (brief IS NULL OR claim IS NOT NULL),
            CHECK (request_id IS NULL OR brief IS NOT NULL)
        );
        CREATE UNIQUE INDEX work_occurrence_pending
            ON work_occurrence(schedule_id) WHERE disposition IS NULL;
        CREATE INDEX work_occurrence_retry
            ON work_occurrence(retry_at, id) WHERE retry_at IS NOT NULL;
        GRANT SELECT, INSERT ON work_action_plan TO jarvis_runtime;
        GRANT SELECT, INSERT, UPDATE ON work_command TO jarvis_runtime;
        GRANT SELECT, INSERT, UPDATE, DELETE ON work_reminder, work_occurrence
            TO jarvis_runtime;
    """,
        execution_options={"no_parameters": True},
    )
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'jarvis_backup') THEN
                GRANT SELECT ON public.work_reminder, public.work_command,
                    public.work_action_plan, public.work_occurrence TO jarvis_backup;
            END IF;
        END $$
    """)
    if zone is not None:
        connection.execute(
            text("""
                INSERT INTO work_reminder (
                    item_id, schedule_id, wake_at, repeat, wake_until,
                    wake_local_date, zone, invalidation
                )
                SELECT id, wake_id, wake_at, repeat, wake_until,
                       wake_local_date, :zone, '{}'::jsonb
                FROM work WHERE wake_id IS NOT NULL
            """),
            {"zone": zone},
        )
    op.drop_table("work")


def downgrade() -> None:
    raise RuntimeError("restore the paired pre-cutover backups")
