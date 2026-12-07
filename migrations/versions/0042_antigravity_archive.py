"""Admit the scoped native Antigravity identity without activating a lane."""

from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE memory_lane
          DROP CONSTRAINT ck_memory_lane_account,
          DROP CONSTRAINT ck_memory_lane_provider,
          ADD CONSTRAINT ck_memory_lane_account CHECK (account IN (
              'codex-personal','codex-work','codex-work2','claude-personal',
              'claude-work','claude-work2','antigravity-personal','jarvis')),
          ADD CONSTRAINT ck_memory_lane_provider CHECK (
              provider IN ('codex','claude','antigravity','jarvis')),
          ADD CONSTRAINT ck_memory_lane_antigravity_identity CHECK (
              (provider = 'antigravity') = (account = 'antigravity-personal')
              AND (provider <> 'antigravity' OR machine = 'macbook'));
        ALTER TABLE source_conversation
          DROP CONSTRAINT ck_source_conversation_provider,
          DROP CONSTRAINT ck_source_conversation_capture_digest,
          DROP CONSTRAINT ck_source_conversation_capture_generation,
          DROP CONSTRAINT ck_source_conversation_pending_baseline,
          DROP CONSTRAINT ck_source_conversation_worker_excluded,
          ADD CONSTRAINT ck_source_conversation_provider CHECK (
              provider IN ('codex','claude','antigravity','jarvis','nexus')),
          ADD CONSTRAINT ck_source_conversation_antigravity_identity CHECK (
              (provider = 'antigravity') = (account = 'antigravity-personal')
              AND (provider <> 'antigravity' OR machine = 'macbook')),
          ADD CONSTRAINT ck_source_conversation_capture_digest CHECK (
              checkpoint_capture_digest IS NULL OR (
                  provider IN ('codex','claude','antigravity')
                  AND checkpoint_event_id IS NOT NULL
                  AND checkpoint_capture_digest ~ '^[0-9a-f]{64}$')),
          ADD CONSTRAINT ck_source_conversation_capture_generation CHECK (
              capture_generation >= 0 AND (capture_generation = 0 OR (
                  provider IN ('codex','claude','antigravity')
                  AND baseline_error IS NULL))),
          ADD CONSTRAINT ck_source_conversation_pending_baseline CHECK (
              baseline_error IS NULL OR (provider IN ('codex','claude','antigravity')
                  AND capture_after_event_id IS NULL AND checkpoint_event_id IS NULL
                  AND checkpoint_native_digest IS NULL AND last_read_at IS NULL
                  AND capture_error IS NULL)),
          ADD CONSTRAINT ck_source_conversation_worker_excluded CHECK (
              NOT worker_excluded OR provider IN ('codex','claude','antigravity'));
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION memory_guard_original() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP IN ('DELETE','TRUNCATE') THEN
            RAISE EXCEPTION 'memory originals are append-only';
          END IF;
          IF TG_OP = 'INSERT' THEN
            IF TG_TABLE_NAME = 'memory_log' THEN
              IF (NEW.agent_submission IS NULL) = (NEW.synthesis IS NULL) THEN
                RAISE EXCEPTION 'new notes require exactly one provenance variant';
              END IF;
            END IF;
            RETURN NEW;
          END IF;
          IF TG_TABLE_NAME = 'memory_lane' THEN
            IF (to_jsonb(NEW) - 'last_inventory_at') IS DISTINCT FROM
               (to_jsonb(OLD) - 'last_inventory_at') THEN
              RAISE EXCEPTION 'memory lane identity is immutable';
            END IF;
          ELSIF TG_TABLE_NAME = 'source_conversation' THEN
            IF OLD.worker_excluded THEN
              IF NEW IS DISTINCT FROM OLD THEN
                RAISE EXCEPTION 'excluded worker progress is immutable';
              END IF;
            ELSIF NEW.worker_excluded THEN
              IF (to_jsonb(NEW) - 'worker_excluded') IS DISTINCT FROM
                 (to_jsonb(OLD) - 'worker_excluded') THEN
                RAISE EXCEPTION 'worker exclusion must freeze existing progress';
              END IF;
            ELSIF OLD.baseline_error IS NOT NULL THEN
              IF NEW.baseline_error IS NOT NULL THEN
                IF (to_jsonb(NEW) - 'baseline_error') IS DISTINCT FROM
                   (to_jsonb(OLD) - 'baseline_error') THEN
                  RAISE EXCEPTION 'pending baseline permits only an error update';
                END IF;
              ELSIF (to_jsonb(NEW) - ARRAY['baseline_error','capture_after_event_id',
                       'captured_from']) IS DISTINCT FROM
                    (to_jsonb(OLD) - ARRAY['baseline_error','capture_after_event_id',
                       'captured_from']) THEN
                RAISE EXCEPTION 'baseline resolution cannot change source progress';
              END IF;
            ELSIF (to_jsonb(NEW) - ARRAY['checkpoint_event_id',
                 'checkpoint_native_digest','checkpoint_capture_digest',
                 'last_read_at','capture_error','capture_generation'])
                 IS DISTINCT FROM
               (to_jsonb(OLD) - ARRAY['checkpoint_event_id','checkpoint_native_digest',
                 'checkpoint_capture_digest','last_read_at','capture_error',
                 'capture_generation']) THEN
              RAISE EXCEPTION 'source conversation identity is immutable';
            ELSIF OLD.provider IN ('codex','claude','antigravity')
                  AND NEW IS DISTINCT FROM OLD
                  AND NEW.capture_generation <> OLD.capture_generation + 1 THEN
              RAISE EXCEPTION 'native capture progress must advance its generation';
            END IF;
          ELSIF TG_TABLE_NAME IN ('source_record','memory_log') THEN
            IF (to_jsonb(NEW) - 'embedding') IS DISTINCT FROM
               (to_jsonb(OLD) - 'embedding') THEN
              RAISE EXCEPTION 'memory original is immutable';
            END IF;
          ELSE
            RAISE EXCEPTION 'memory leaf links are immutable';
          END IF;
          RETURN NEW;
        END $$
    """)


def downgrade() -> None:
    raise RuntimeError("restore the pre-migration backup")
