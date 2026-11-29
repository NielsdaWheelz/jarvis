"""Separate owner-initiated subscriber turns from main work."""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE message ADD COLUMN route_owner text NOT NULL DEFAULT 'main';
        ALTER TABLE message ADD CONSTRAINT ck_message_route_owner CHECK (
            route_owner = 'main' OR
            (route_owner = 'antigravity_personal' AND role = 'owner'
             AND source = 'web' AND control_kind IS NULL)
        );
        ALTER TABLE native_input_delivery DROP CONSTRAINT ck_native_input_delivery_mode;
        ALTER TABLE native_input_delivery ADD CONSTRAINT ck_native_input_delivery_mode
            CHECK (mode IN ('initial', 'steer', 'interactive'));
        ALTER TABLE native_input_delivery
            ADD CONSTRAINT ck_native_input_delivery_interactive
            CHECK (mode <> 'interactive' OR (
                state = 'recorded' AND was_waking AND provider_evidence IS NULL
            ));
        CREATE TABLE owner_chat_route (
            conversation_id text PRIMARY KEY,
            route text NOT NULL,
            model text,
            effort text,
            CONSTRAINT ck_owner_chat_route_selection CHECK ((
                (route = 'main' AND model IS NULL AND effort IS NULL) OR
                (route = 'antigravity_personal'
                 AND length(model) BETWEEN 1 AND 128
                 AND length(effort) BETWEEN 1 AND 64)
            ) IS TRUE)
        );
        CREATE TABLE agy_session_binding (
            id uuid PRIMARY KEY,
            conversation_id text NOT NULL,
            host_profile text NOT NULL,
            cwd text NOT NULL,
            native_session_id text NOT NULL,
            retired_at timestamptz,
            UNIQUE(host_profile, native_session_id)
        );
        CREATE UNIQUE INDEX uq_agy_session_binding_current
            ON agy_session_binding(conversation_id) WHERE retired_at IS NULL;
        CREATE TABLE agy_chat_turn (
            app_turn_id uuid PRIMARY KEY REFERENCES message(id),
            conversation_id text NOT NULL,
            binding_id uuid REFERENCES agy_session_binding(id),
            attempt_id uuid UNIQUE REFERENCES native_attempt(id),
            model text NOT NULL,
            effort text NOT NULL,
            request_digest text NOT NULL,
            state text NOT NULL DEFAULT 'queued',
            stop_reason text,
            result jsonb,
            CONSTRAINT ck_agy_chat_turn_state CHECK (
                state IN ('queued', 'prepared', 'possibly_sent', 'settled', 'unknown')
            ),
            CONSTRAINT ck_agy_chat_turn_binding CHECK (
                state <> 'possibly_sent' OR
                (binding_id IS NOT NULL AND attempt_id IS NOT NULL)
            )
        );
        CREATE UNIQUE INDEX uq_agy_chat_turn_current
            ON agy_chat_turn(conversation_id)
            WHERE state IN ('prepared', 'possibly_sent');
        CREATE TABLE agy_tool_call (
            app_turn_id uuid NOT NULL REFERENCES agy_chat_turn(app_turn_id),
            bridge_id text NOT NULL,
            rpc_id text NOT NULL,
            argument_digest text NOT NULL,
            app_invocation uuid NOT NULL UNIQUE,
            receipt jsonb,
            PRIMARY KEY (app_turn_id, bridge_id, rpc_id)
        );
        CREATE TABLE agy_permission_receipt (
            app_turn_id uuid NOT NULL REFERENCES agy_chat_turn(app_turn_id),
            permission_id text NOT NULL,
            option_id text NOT NULL,
            PRIMARY KEY (app_turn_id, permission_id)
        );
        GRANT SELECT, INSERT ON agy_permission_receipt TO jarvis_runtime;
        GRANT SELECT ON owner_chat_route TO jarvis_runtime;
        GRANT SELECT, INSERT, UPDATE ON agy_session_binding,
            agy_chat_turn, agy_tool_call TO jarvis_runtime;
        DO $$ BEGIN
            IF to_regrole('jarvis_backup') IS NOT NULL THEN
                GRANT SELECT ON owner_chat_route, agy_session_binding, agy_chat_turn,
                    agy_tool_call, agy_permission_receipt TO jarvis_backup;
            END IF;
        END $$;
    """)


def downgrade() -> None:
    raise RuntimeError("subscriber route cut requires forward repair")
