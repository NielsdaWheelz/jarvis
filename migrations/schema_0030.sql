-- the 0030 application schema. keep this revision fixed for installed databases.
-- database ownership, pgvector and cluster logins belong to the provisioner.
SET LOCAL search_path = public, pg_catalog;

CREATE FUNCTION jarvis_attachment_source_key(value jsonb)
 RETURNS text
 LANGUAGE sql
 IMMUTABLE STRICT
AS $function$
        SELECT encode(sha256(convert_to('{' || string_agg(
          to_jsonb(key)::text || ':' || item::text, ',' ORDER BY key COLLATE "C")
          || '}', 'UTF8')), 'hex') FROM jsonb_each(value) AS entry(key,item)
      $function$;

CREATE FUNCTION jarvis_attachment_source_valid(value jsonb)
 RETURNS boolean
 LANGUAGE plpgsql
 IMMUTABLE STRICT
AS $function$
      DECLARE field text; item jsonb;
      BEGIN
        IF jsonb_typeof(value) <> 'object' THEN RETURN false; END IF;
        IF value->>'kind' = 'web' THEN
          RETURN (value ?& ARRAY['kind','submission_id','slot']
            AND value - ARRAY['kind','submission_id','slot'] = '{}'::jsonb
            AND jsonb_typeof(value->'submission_id') = 'string'
            AND value->>'submission_id' ~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
            AND jsonb_typeof(value->'slot') = 'number'
            AND value->>'slot' ~ '^[0-9]$') IS TRUE;
        ELSIF value->>'kind' = 'discord' THEN
          IF NOT value ?& ARRAY['kind','guild_id','channel_id','message_id',
            'attachment_id'] OR value - ARRAY['kind','guild_id','channel_id',
            'message_id','attachment_id'] <> '{}'::jsonb THEN RETURN false; END IF;
          FOREACH field IN ARRAY ARRAY['guild_id','channel_id','message_id',
            'attachment_id'] LOOP
            IF jsonb_typeof(value->field) <> 'string'
              OR value->>field !~ '^[1-9][0-9]{0,19}$' THEN RETURN false; END IF;
            IF (value->>field)::numeric > 18446744073709551615
              THEN RETURN false; END IF;
          END LOOP;
          RETURN true;
        ELSIF value->>'kind' = 'gmail' THEN
          IF NOT value ?& ARRAY['kind','account','message_id','part_id'] OR
            value - ARRAY['kind','account','message_id','part_id'] <> '{}'::jsonb
            THEN RETURN false; END IF;
          FOREACH field IN ARRAY ARRAY['account','message_id','part_id'] LOOP
            item := value->field;
            IF jsonb_typeof(item) <> 'string' OR
              octet_length(value->>field) > 1024 OR
              (field <> 'part_id' AND octet_length(value->>field) = 0)
              THEN RETURN false; END IF;
          END LOOP;
          RETURN true;
        END IF;
        RETURN false;
      END $function$;

CREATE FUNCTION jarvis_attachment_manifest_valid(value jsonb)
 RETURNS boolean
 LANGUAGE plpgsql
 IMMUTABLE STRICT
AS $function$
      DECLARE entry jsonb; seen text[] := '{}'; identifier uuid;
      BEGIN
        IF jsonb_typeof(value) <> 'array' THEN RETURN false; END IF;
        IF jsonb_array_length(value) NOT BETWEEN 1 AND 10 THEN RETURN false; END IF;
        FOR entry IN SELECT * FROM jsonb_array_elements(value) LOOP
          IF jsonb_typeof(entry) <> 'object' OR NOT entry ?& ARRAY[
            'id','name','name_truncated','media_type','advertised_size'] OR
            entry - ARRAY['id','name','name_truncated','media_type',
              'advertised_size'] <> '{}'::jsonb OR
            jsonb_typeof(entry->'id') <> 'string' OR
            jsonb_typeof(entry->'name_truncated') <> 'boolean' THEN
            RETURN false;
          END IF;
          BEGIN identifier := (entry->>'id')::uuid;
          EXCEPTION WHEN invalid_text_representation THEN RETURN false; END;
          IF identifier::text <> entry->>'id' OR identifier::text = ANY(seen)
            THEN RETURN false; END IF;
          seen := array_append(seen, identifier::text);
          IF entry->'name' <> 'null'::jsonb AND
            (jsonb_typeof(entry->'name') <> 'string' OR
              octet_length(entry->>'name') > 240) THEN RETURN false; END IF;
          IF entry->'media_type' <> 'null'::jsonb AND
            (jsonb_typeof(entry->'media_type') <> 'string' OR
              octet_length(entry->>'media_type') > 255) THEN RETURN false; END IF;
          IF entry->'advertised_size' <> 'null'::jsonb THEN
            IF jsonb_typeof(entry->'advertised_size') <> 'number' OR
              entry->>'advertised_size' !~ '^[0-9]+$' THEN RETURN false; END IF;
            IF (entry->>'advertised_size')::numeric > 9223372036854775807
              THEN RETURN false; END IF;
          END IF;
        END LOOP;
        RETURN true;
      END $function$;

CREATE SEQUENCE message_control_sequence;

CREATE TABLE message (
    id uuid NOT NULL,
    role text NOT NULL,
    text text NOT NULL,
    source text NOT NULL,
    source_conversation_id text NOT NULL,
    source_message_id text,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at timestamptz,
    processing_attempts integer NOT NULL DEFAULT 0,
    processing_parked_at timestamptz,
    trace jsonb NOT NULL DEFAULT '{}'::jsonb,
    request_state text,
    wait_reason text,
    control_kind text,
    control_sequence integer,
    control_targets uuid[],
    memory_admitted boolean NOT NULL DEFAULT false,
    parent_request_id uuid,
    native_retry_after timestamptz,
    home jsonb,
    route_owner text NOT NULL DEFAULT 'main'::text,
    CONSTRAINT pk_message PRIMARY KEY (id),
    CONSTRAINT message_control_sequence_key UNIQUE (control_sequence),
    CONSTRAINT uq_message_source_identity UNIQUE (source, source_message_id),
    CONSTRAINT message_parent_request_id_fkey
        FOREIGN KEY (parent_request_id) REFERENCES message(id) ON DELETE RESTRICT,
    CONSTRAINT ck_message_attachment_manifest
        CHECK (NOT trace ? 'attachment_manifest' OR (role = 'owner' AND source IN
            ('discord','web') AND jarvis_attachment_manifest_valid(trace->'attachment_manifest'))
            IS TRUE),
    CONSTRAINT ck_message_attempts_nonnegative CHECK (processing_attempts >= 0),
    CONSTRAINT ck_message_control
        CHECK (control_kind IS NULL AND control_sequence IS NULL AND control_targets IS NULL OR
            (control_kind IN ('stop', 'pause', 'resume')) AND control_sequence > 0 AND
            control_targets IS NOT NULL),
    CONSTRAINT ck_message_request_state
        CHECK (request_state IS NULL OR request_state IN ('pending', 'waiting', 'completed',
            'stopped')),
    CONSTRAINT ck_message_role CHECK (role IN ('owner', 'assistant', 'host')),
    CONSTRAINT ck_message_route_owner
        CHECK (route_owner = 'main' OR (route_owner = 'antigravity_personal' AND role = 'owner'
            AND source = 'web' AND control_kind IS NULL)),
    CONSTRAINT ck_message_source_conversation_nonempty
        CHECK (length(source_conversation_id) > 0),
    CONSTRAINT ck_message_source_nonempty CHECK (length(source) > 0),
    CONSTRAINT ck_message_text_nonempty
        CHECK (length(text) > 0 OR (role = 'owner' AND source IN ('discord','web') AND
            jarvis_attachment_manifest_valid(trace->'attachment_manifest')) IS TRUE),
    CONSTRAINT ck_message_trace_bounded CHECK (pg_column_size(trace) <= 16384),
    CONSTRAINT ck_message_trace_object CHECK (jsonb_typeof(trace) = 'object'),
    CONSTRAINT ck_message_wait_reason
        CHECK (wait_reason IS NULL OR wait_reason IN ('approval', 'external_reconciliation',
            'owner_input', 'configuration')),
    CONSTRAINT ck_message_wait_reason_required
        CHECK ((request_state IS NOT DISTINCT FROM 'waiting') = (wait_reason IS NOT NULL))
);
CREATE INDEX ix_message_unresolved_request
    ON message (source_conversation_id, created_at, id) WHERE request_state IN ('pending',
        'waiting');
CREATE INDEX ix_message_waking_pending
    ON message (source_conversation_id, created_at, id) WHERE (role IN ('owner', 'host')) AND
        processed_at IS NULL AND processing_parked_at IS NULL;

CREATE TABLE owner_shown (
    message_id uuid NOT NULL,
    shown_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    via text NOT NULL,
    CONSTRAINT pk_owner_shown PRIMARY KEY (message_id),
    CONSTRAINT fk_owner_shown_message_id_message
        FOREIGN KEY (message_id) REFERENCES message(id),
    CONSTRAINT ck_owner_shown_via CHECK (via IN ('observed', 'cleared', 'cutover'))
);

CREATE TABLE owner_chat_route (
    conversation_id text NOT NULL,
    route text NOT NULL,
    model text,
    effort text,
    CONSTRAINT owner_chat_route_pkey PRIMARY KEY (conversation_id),
    CONSTRAINT ck_owner_chat_route_selection
        CHECK ((route = 'main' AND model IS NULL AND effort IS NULL OR route =
            'antigravity_personal' AND length(model) >= 1 AND length(model) <= 128 AND
            length(effort) >= 1 AND length(effort) <= 64) IS TRUE)
);

CREATE TABLE native_attempt (
    id uuid NOT NULL,
    conversation_id text NOT NULL,
    attempt_seq integer NOT NULL,
    owner_epoch text NOT NULL,
    request_fingerprint text NOT NULL,
    request jsonb NOT NULL,
    native_binding jsonb,
    submission_evidence jsonb,
    local_outcome jsonb,
    terminal jsonb,
    product_outcome jsonb,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    armed_at timestamptz NOT NULL,
    fenced_at timestamptz,
    terminal_at timestamptz,
    memory_admitted boolean NOT NULL DEFAULT false,
    recovery_pending boolean NOT NULL DEFAULT false,
    stock_observations_pending boolean NOT NULL DEFAULT false,
    CONSTRAINT pk_native_attempt PRIMARY KEY (id),
    CONSTRAINT uq_native_attempt_conversation_id UNIQUE (conversation_id, attempt_seq),
    CONSTRAINT ck_native_attempt_fingerprint CHECK (request_fingerprint ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_native_attempt_local_outcome_object
        CHECK (local_outcome IS NULL OR jsonb_typeof(local_outcome) = 'object'),
    CONSTRAINT ck_native_attempt_native_binding_object
        CHECK (native_binding IS NULL OR jsonb_typeof(native_binding) = 'object'),
    CONSTRAINT ck_native_attempt_product_outcome_object
        CHECK (product_outcome IS NULL OR jsonb_typeof(product_outcome) = 'object'),
    CONSTRAINT ck_native_attempt_product_terminal
        CHECK (product_outcome IS NULL OR terminal IS NOT NULL),
    CONSTRAINT ck_native_attempt_request_object CHECK (jsonb_typeof(request) = 'object'),
    CONSTRAINT ck_native_attempt_sequence_positive CHECK (attempt_seq > 0),
    CONSTRAINT ck_native_attempt_stock_observation_admitted
        CHECK (NOT stock_observations_pending OR memory_admitted),
    CONSTRAINT ck_native_attempt_submission_evidence_object
        CHECK (submission_evidence IS NULL OR jsonb_typeof(submission_evidence) = 'object'),
    CONSTRAINT ck_native_attempt_terminal_object
        CHECK (terminal IS NULL OR jsonb_typeof(terminal) = 'object'),
    CONSTRAINT ck_native_attempt_terminal_time
        CHECK ((terminal IS NULL) = (terminal_at IS NULL))
);
CREATE INDEX ix_native_attempt_pending_loss
    ON native_attempt (conversation_id, attempt_seq) WHERE recovery_pending AND fenced_at IS NOT
        NULL;
CREATE INDEX ix_native_attempt_unsettled_seal
    ON native_attempt (conversation_id, attempt_seq) INCLUDE (id) WHERE terminal_at IS NOT NULL
        AND product_outcome IS NULL;
CREATE UNIQUE INDEX uq_native_attempt_active
    ON native_attempt (conversation_id) WHERE fenced_at IS NULL AND product_outcome IS NULL;

CREATE TABLE agy_session_binding (
    id uuid NOT NULL,
    conversation_id text NOT NULL,
    host_profile text NOT NULL,
    cwd text NOT NULL,
    native_session_id text NOT NULL,
    retired_at timestamptz,
    CONSTRAINT agy_session_binding_pkey PRIMARY KEY (id),
    CONSTRAINT agy_session_binding_host_profile_native_session_id_key
        UNIQUE (host_profile, native_session_id)
);
CREATE UNIQUE INDEX uq_agy_session_binding_current
    ON agy_session_binding (conversation_id) WHERE retired_at IS NULL;

CREATE TABLE agy_chat_turn (
    app_turn_id uuid NOT NULL,
    conversation_id text NOT NULL,
    binding_id uuid,
    attempt_id uuid,
    model text NOT NULL,
    effort text NOT NULL,
    request_digest text NOT NULL,
    state text NOT NULL DEFAULT 'queued'::text,
    stop_reason text,
    result jsonb,
    CONSTRAINT agy_chat_turn_pkey PRIMARY KEY (app_turn_id),
    CONSTRAINT agy_chat_turn_attempt_id_key UNIQUE (attempt_id),
    CONSTRAINT agy_chat_turn_app_turn_id_fkey
        FOREIGN KEY (app_turn_id) REFERENCES message(id),
    CONSTRAINT agy_chat_turn_attempt_id_fkey
        FOREIGN KEY (attempt_id) REFERENCES native_attempt(id),
    CONSTRAINT agy_chat_turn_binding_id_fkey
        FOREIGN KEY (binding_id) REFERENCES agy_session_binding(id),
    CONSTRAINT ck_agy_chat_turn_binding
        CHECK (state <> 'possibly_sent' OR binding_id IS NOT NULL AND attempt_id IS NOT NULL),
    CONSTRAINT ck_agy_chat_turn_state
        CHECK (state IN ('queued', 'prepared', 'possibly_sent', 'settled', 'unknown'))
);
CREATE UNIQUE INDEX uq_agy_chat_turn_current
    ON agy_chat_turn (conversation_id) WHERE state IN ('prepared', 'possibly_sent');

CREATE TABLE agy_tool_call (
    app_turn_id uuid NOT NULL,
    bridge_id text NOT NULL,
    rpc_id text NOT NULL,
    argument_digest text NOT NULL,
    app_invocation uuid NOT NULL,
    receipt jsonb,
    CONSTRAINT agy_tool_call_pkey PRIMARY KEY (app_turn_id, bridge_id, rpc_id),
    CONSTRAINT agy_tool_call_app_invocation_key UNIQUE (app_invocation),
    CONSTRAINT agy_tool_call_app_turn_id_fkey
        FOREIGN KEY (app_turn_id) REFERENCES agy_chat_turn(app_turn_id)
);

CREATE TABLE agy_permission_receipt (
    app_turn_id uuid NOT NULL,
    permission_id text NOT NULL,
    option_id text NOT NULL,
    CONSTRAINT agy_permission_receipt_pkey PRIMARY KEY (app_turn_id, permission_id),
    CONSTRAINT agy_permission_receipt_app_turn_id_fkey
        FOREIGN KEY (app_turn_id) REFERENCES agy_chat_turn(app_turn_id)
);

CREATE TABLE native_invocation (
    id uuid NOT NULL,
    attempt_id uuid NOT NULL,
    ordinal integer NOT NULL,
    native_call_id text NOT NULL,
    request_message_id uuid,
    tool_id text NOT NULL,
    proposal_digest text NOT NULL,
    proposal jsonb NOT NULL,
    frozen_contract jsonb NOT NULL,
    validation text NOT NULL,
    validation_error jsonb,
    read_position text,
    action_id uuid,
    reply_receipt jsonb,
    reply_recorded_at timestamptz,
    CONSTRAINT pk_native_invocation PRIMARY KEY (id),
    CONSTRAINT uq_native_invocation_call UNIQUE (attempt_id, native_call_id),
    CONSTRAINT uq_native_invocation_ordinal UNIQUE (attempt_id, ordinal),
    CONSTRAINT fk_native_invocation_attempt_id_native_attempt
        FOREIGN KEY (attempt_id) REFERENCES native_attempt(id) ON DELETE RESTRICT,
    CONSTRAINT fk_native_invocation_request_message_id_message
        FOREIGN KEY (request_message_id) REFERENCES message(id) ON DELETE RESTRICT,
    CONSTRAINT ck_native_invocation_contract_object
        CHECK (jsonb_typeof(frozen_contract) = 'object'),
    CONSTRAINT ck_native_invocation_digest CHECK (proposal_digest ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_native_invocation_one_execution
        CHECK (read_position IS NULL OR action_id IS NULL),
    CONSTRAINT ck_native_invocation_ordinal_positive CHECK (ordinal > 0),
    CONSTRAINT ck_native_invocation_proposal_object
        CHECK (jsonb_typeof(proposal) = 'object'),
    CONSTRAINT ck_native_invocation_rejected_execution
        CHECK (validation <> 'rejected' OR (read_position IS NULL AND action_id IS NULL AND
            request_message_id IS NULL)),
    CONSTRAINT ck_native_invocation_reply_time
        CHECK ((reply_receipt IS NULL) = (reply_recorded_at IS NULL)),
    CONSTRAINT ck_native_invocation_validation
        CHECK (validation IN ('accepted', 'rejected')),
    CONSTRAINT ck_native_invocation_validation_error
        CHECK ((validation = 'rejected') = (validation_error IS NOT NULL)),
    CONSTRAINT ck_native_invocation_write_origin
        CHECK ((validation = 'accepted' AND frozen_contract->>'effect' = 'Write' AND tool_id NOT
            IN ('memory.save_note', 'approval.respond')) IS NOT DISTINCT FROM (request_message_id
            IS NOT NULL))
);

CREATE TABLE native_input_delivery (
    attempt_id uuid NOT NULL,
    message_id uuid NOT NULL,
    ordinal integer NOT NULL,
    delivery_id text NOT NULL,
    mode text NOT NULL,
    state text NOT NULL,
    provider_evidence jsonb,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    was_waking boolean NOT NULL DEFAULT false,
    CONSTRAINT pk_native_input_delivery PRIMARY KEY (attempt_id, message_id),
    CONSTRAINT uq_native_input_delivery_attempt_id UNIQUE (attempt_id, ordinal),
    CONSTRAINT fk_native_input_delivery_attempt_id_native_attempt
        FOREIGN KEY (attempt_id) REFERENCES native_attempt(id) ON DELETE RESTRICT,
    CONSTRAINT fk_native_input_delivery_message_id_message
        FOREIGN KEY (message_id) REFERENCES message(id) ON DELETE RESTRICT,
    CONSTRAINT ck_native_input_delivery_interactive
        CHECK (mode <> 'interactive' OR (state = 'recorded' AND was_waking AND provider_evidence
            IS NULL)),
    CONSTRAINT ck_native_input_delivery_mode
        CHECK (mode IN ('initial', 'steer', 'interactive')),
    CONSTRAINT ck_native_input_delivery_ordinal_positive CHECK (ordinal > 0),
    CONSTRAINT ck_native_input_delivery_state
        CHECK (state IN ('prepared', 'sent', 'queued', 'recorded', 'rejected'))
);

CREATE TABLE model_decision (
    decision_id text NOT NULL,
    scope_key text NOT NULL,
    thread_id text,
    first_input_id uuid,
    ordinal integer NOT NULL,
    request_fingerprint text NOT NULL,
    request jsonb NOT NULL,
    terminal jsonb,
    host_evidence jsonb,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at timestamptz,
    submission jsonb,
    CONSTRAINT pk_model_decision PRIMARY KEY (decision_id),
    CONSTRAINT uq_model_decision_scope_ordinal UNIQUE (scope_key, ordinal),
    CONSTRAINT fk_model_decision_first_input_id_message
        FOREIGN KEY (first_input_id) REFERENCES message(id) ON DELETE RESTRICT,
    CONSTRAINT ck_model_decision_completion
        CHECK ((terminal IS NULL) = (completed_at IS NULL)),
    CONSTRAINT ck_model_decision_exclusive_outcome
        CHECK (terminal IS NULL OR submission IS NULL),
    CONSTRAINT ck_model_decision_fingerprints
        CHECK (decision_id ~ '^[0-9a-f]{64}$' AND request_fingerprint ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_model_decision_ordinal_positive CHECK (ordinal > 0),
    CONSTRAINT ck_model_decision_request_object CHECK (jsonb_typeof(request) = 'object'),
    CONSTRAINT ck_model_decision_submission_object
        CHECK (submission IS NULL OR jsonb_typeof(submission) = 'object'),
    CONSTRAINT ck_model_decision_terminal_object
        CHECK (terminal IS NULL OR jsonb_typeof(terminal) = 'object'),
    CONSTRAINT ck_model_decision_thread_scope
        CHECK ((thread_id IS NULL) = (first_input_id IS NULL))
);

CREATE TABLE read_position (
    position text NOT NULL,
    contract jsonb NOT NULL,
    state text NOT NULL,
    reservation jsonb,
    result json,
    settlement jsonb,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_read_position PRIMARY KEY ("position"),
    CONSTRAINT ck_read_position_completion
        CHECK ((state = 'completed') = (result IS NOT NULL AND settlement IS NOT NULL)),
    CONSTRAINT ck_read_position_contract_object CHECK (jsonb_typeof(contract) = 'object'),
    CONSTRAINT ck_read_position_state
        CHECK (state IN ('prepared', 'dispatched', 'uncertain', 'completed'))
);

CREATE TABLE action (
    id uuid NOT NULL,
    tool_name text NOT NULL,
    arguments jsonb NOT NULL,
    execution_contract jsonb NOT NULL,
    status text NOT NULL,
    attempts integer NOT NULL DEFAULT 0,
    execute_after timestamptz,
    origin_message_id uuid NOT NULL,
    approval_message_id uuid,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_at timestamptz,
    completed_at timestamptz,
    result jsonb,
    supersedes_action_id uuid,
    CONSTRAINT pk_action PRIMARY KEY (id),
    CONSTRAINT action_supersedes_action_id_key UNIQUE (supersedes_action_id),
    CONSTRAINT uq_action_approval_message_id UNIQUE (approval_message_id),
    CONSTRAINT action_supersedes_action_id_fkey
        FOREIGN KEY (supersedes_action_id) REFERENCES action(id) ON DELETE RESTRICT,
    CONSTRAINT fk_action_approval_message_id_message
        FOREIGN KEY (approval_message_id) REFERENCES message(id) ON DELETE RESTRICT,
    CONSTRAINT fk_action_origin_message_id_message
        FOREIGN KEY (origin_message_id) REFERENCES message(id) ON DELETE RESTRICT,
    CONSTRAINT ck_action_arguments_object CHECK (jsonb_typeof(arguments) = 'object'),
    CONSTRAINT ck_action_attempts_nonnegative CHECK (attempts >= 0),
    CONSTRAINT ck_action_execution_contract_object
        CHECK (jsonb_typeof(execution_contract) = 'object'),
    CONSTRAINT ck_action_result_object
        CHECK (result IS NULL OR jsonb_typeof(result) = 'object'),
    CONSTRAINT ck_action_status
        CHECK (status IN ('queued', 'awaiting_approval', 'executing', 'succeeded', 'failed',
            'uncertain', 'cancelled')),
    CONSTRAINT ck_action_terminal_completion
        CHECK ((status IN ('succeeded', 'failed', 'uncertain', 'cancelled')) = (completed_at IS
            NOT NULL)),
    CONSTRAINT ck_action_tool_name_nonempty CHECK (length(tool_name) > 0)
);
CREATE INDEX ix_action_status_execute_after
    ON action (status, execute_after);

CREATE TABLE work (
    id uuid NOT NULL,
    title text NOT NULL,
    state text NOT NULL,
    content text NOT NULL DEFAULT ''::text,
    due_date date,
    wake_id uuid,
    wake_at timestamptz,
    repeat jsonb,
    wake_local_date date,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    wake_until date,
    CONSTRAINT work_pkey PRIMARY KEY (id),
    CONSTRAINT work_wake_id_fkey
        FOREIGN KEY (wake_id) REFERENCES action(id) ON DELETE RESTRICT,
    CONSTRAINT ck_work_content CHECK (octet_length(content) <= 8192),
    CONSTRAINT ck_work_schedule
        CHECK (((wake_id IS NULL AND wake_at IS NULL AND repeat IS NULL AND wake_local_date IS
            NULL) OR (wake_id IS NOT NULL AND wake_at IS NOT NULL AND state NOT IN
            ('done','cancelled') AND ((repeat IS NULL AND wake_local_date IS NULL) OR
            (jsonb_typeof(repeat) = 'object' AND ((repeat->>'type' = 'interval' AND
            wake_local_date IS NULL) OR (repeat->>'type' IN ('daily','weekly','monthly') AND
            wake_local_date IS NOT NULL)))))) IS TRUE),
    CONSTRAINT ck_work_state
        CHECK (state IN ('doing_now','blocked','next_up','backlog','done','cancelled')),
    CONSTRAINT ck_work_title CHECK (title ~ '[^[:space:]]' AND octet_length(title) <= 240),
    CONSTRAINT ck_work_wake_until
        CHECK (wake_until IS NULL OR (wake_at IS NOT NULL AND repeat IS NOT NULL))
);
CREATE INDEX ix_work_due
    ON work (wake_at, id) WHERE wake_at IS NOT NULL;

CREATE TABLE event_cursor (
    account_id text NOT NULL,
    enabled boolean NOT NULL,
    progress jsonb NOT NULL,
    next_poll_at timestamptz,
    last_success_at timestamptz,
    error jsonb,
    CONSTRAINT pk_event_cursor PRIMARY KEY (account_id),
    CONSTRAINT ck_event_cursor_error
        CHECK ((error IS NULL OR (jsonb_typeof(error)='object' AND error ?&
            ARRAY['episode_id','code','since','retry_count'] AND error -
            ARRAY['episode_id','code','since','retry_count'] = '{}'::jsonb AND error->>'code' IN
            ('TransportUnavailable','RateLimited','AuthUnavailable','Forbidden','InvalidResponse','ResponseTooLarge','CursorExpired','AckUncertain','ConsentRequired','LabelUnavailable','Partial')
            AND jsonb_typeof(error->'retry_count')='number' AND (error->>'retry_count')::numeric
            BETWEEN 1 AND 5 AND (error->>'retry_count')::numeric =
            trunc((error->>'retry_count')::numeric))) IS TRUE),
    CONSTRAINT ck_event_cursor_identity CHECK (octet_length(account_id) BETWEEN 1 AND 1024),
    CONSTRAINT ck_event_cursor_progress
        CHECK (((jsonb_typeof(progress) = 'object' AND progress ?&
            ARRAY['history_id','page_token','consumed','prefix_sha256'] AND progress -
            ARRAY['history_id','page_token','consumed','prefix_sha256'] = '{}'::jsonb AND
            jsonb_typeof(progress->'consumed')='number' AND (progress->>'consumed')::numeric
            BETWEEN 0 AND 9007199254740991 AND (progress->>'consumed')::numeric =
            trunc((progress->>'consumed')::numeric) AND ((progress->>'consumed')::numeric = 0) =
            (progress->'prefix_sha256' = 'null'::jsonb) AND (progress->'prefix_sha256' =
            'null'::jsonb OR progress->>'prefix_sha256' ~ '^[0-9a-f]{64}$') AND
            (progress->'history_id' <> 'null'::jsonb OR (progress->'page_token'='null'::jsonb AND
            (progress->>'consumed')::numeric=0))) IS TRUE OR (jsonb_typeof(progress) = 'object'
            AND progress ?& ARRAY['grant_id','label_id','ack','residual'] AND progress -
            ARRAY['grant_id','label_id','ack','residual'] = '{}'::jsonb AND
            jsonb_typeof(progress->'grant_id')='string' AND progress->>'grant_id' ~
            '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' AND
            jsonb_typeof(progress->'label_id')='string' AND octet_length(progress->>'label_id')
            BETWEEN 1 AND 1024 AND (progress->'ack'='null'::jsonb OR
            (progress->'residual'='null'::jsonb AND jsonb_typeof(progress->'ack')='object' AND
            (progress->'ack') ?& ARRAY['message_id','phase'] AND (progress->'ack') -
            ARRAY['message_id','phase']='{}'::jsonb AND
            jsonb_typeof(progress#>'{ack,message_id}')='string' AND
            octet_length(progress#>>'{ack,message_id}') BETWEEN 1 AND 1024 AND
            progress#>>'{ack,phase}' IN ('ready','entered'))) AND
            (progress->'residual'='null'::jsonb OR (jsonb_typeof(progress->'residual')='object'
            AND (progress->'residual') ?& ARRAY['total','recheck_at'] AND (progress->'residual') -
            ARRAY['total','recheck_at']='{}'::jsonb AND
            jsonb_typeof(progress#>'{residual,total}')='number' AND progress#>>'{residual,total}'
            ~ '^[1-9][0-9]*$' AND jsonb_typeof(progress#>'{residual,recheck_at}')='string'))) IS
            TRUE))
);

CREATE TABLE gmail_usage (
    project_id text NOT NULL,
    pacific_day date NOT NULL,
    units integer NOT NULL,
    CONSTRAINT pk_gmail_usage PRIMARY KEY (project_id),
    CONSTRAINT ck_gmail_usage_project_id CHECK (length(project_id) > 0),
    CONSTRAINT ck_gmail_usage_units CHECK (units BETWEEN 0 AND 5000)
);

CREATE TABLE mail_editor_operation (
    google_sub text NOT NULL,
    draft_id text NOT NULL,
    generation bigint NOT NULL DEFAULT 0,
    operation_id uuid,
    kind text,
    request_digest text,
    base_revision text,
    desired_digest text,
    state text,
    provider_result jsonb,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_mail_editor_operation PRIMARY KEY (google_sub, draft_id),
    CONSTRAINT uq_mail_editor_operation_operation_id UNIQUE (operation_id),
    CONSTRAINT ck_mail_editor_operation_identity
        CHECK (length(google_sub) > 0 AND length(draft_id) > 0),
    CONSTRAINT ck_mail_editor_operation_operation
        CHECK (generation = 0 AND operation_id IS NULL AND kind IS NULL AND request_digest IS NULL
            AND base_revision IS NULL AND desired_digest IS NULL AND state IS NULL AND
            provider_result IS NULL OR generation > 0 AND operation_id IS NOT NULL AND kind IS NOT
            NULL AND state IS NOT NULL AND request_digest IS NOT NULL AND base_revision IS NOT
            NULL AND desired_digest IS NOT NULL AND request_digest ~ '^[0-9a-f]{64}$' AND
            base_revision ~ '^[0-9a-f]{64}$' AND desired_digest ~ '^[0-9a-f]{64}$' AND (kind =
            'save' AND (state IN ('entered', 'saved', 'failed', 'save_unknown')) OR kind = 'send'
            AND (state IN ('entered', 'sent', 'failed', 'send_unknown')))),
    CONSTRAINT ck_mail_editor_operation_result
        CHECK ((CASE WHEN state='saved' THEN jsonb_typeof(provider_result)='object' AND
            provider_result ?& ARRAY['message_id','version','files','confirmation'] AND
            provider_result - ARRAY['message_id','version','files','confirmation']='{}'::jsonb
            WHEN state='sent' THEN jsonb_typeof(provider_result)='object' AND provider_result ?
            'message_id' AND provider_result - 'message_id'='{}'::jsonb ELSE provider_result IS
            NULL OR (jsonb_typeof(provider_result)='object' AND provider_result -
            ARRAY['ack_id','reason','retry_after']='{}'::jsonb) END) IS TRUE)
);

CREATE TABLE attachment (
    id uuid NOT NULL,
    source jsonb NOT NULL,
    source_key text NOT NULL,
    origin_message_id uuid NOT NULL,
    capture_action_id uuid,
    filename text,
    media_type text,
    advertised_size bigint,
    size_bytes bigint,
    sha256 text,
    state text NOT NULL,
    prior_put_entered_at timestamptz,
    stored_at timestamptz,
    deleted_at timestamptz,
    delete_action_id uuid,
    error text,
    created_at timestamptz NOT NULL,
    drive_subject text,
    drive_file_id text,
    filing_action_id uuid,
    verified_at timestamptz,
    disposition text,
    CONSTRAINT attachment_pkey PRIMARY KEY (id),
    CONSTRAINT attachment_capture_action_id_key UNIQUE (capture_action_id),
    CONSTRAINT attachment_filing_action_id_key UNIQUE (filing_action_id),
    CONSTRAINT attachment_capture_action_id_fkey
        FOREIGN KEY (capture_action_id) REFERENCES action(id) ON DELETE RESTRICT,
    CONSTRAINT attachment_delete_action_id_fkey
        FOREIGN KEY (delete_action_id) REFERENCES action(id) ON DELETE RESTRICT,
    CONSTRAINT attachment_filing_action_id_fkey
        FOREIGN KEY (filing_action_id) REFERENCES action(id) ON DELETE RESTRICT,
    CONSTRAINT attachment_origin_message_id_fkey
        FOREIGN KEY (origin_message_id) REFERENCES message(id) ON DELETE RESTRICT,
    CONSTRAINT ck_attachment_advertised_size
        CHECK (advertised_size IS NULL OR advertised_size >= 0),
    CONSTRAINT ck_attachment_bytes
        CHECK (((size_bytes IS NULL AND sha256 IS NULL) OR (size_bytes BETWEEN 0 AND 104857600 AND
            sha256 ~ '^[0-9a-f]{64}$')) IS TRUE),
    CONSTRAINT ck_attachment_capture
        CHECK (CASE WHEN source->>'kind' = 'web' THEN capture_action_id IS NULL AND size_bytes IS
            NOT NULL AND advertised_size IS NOT DISTINCT FROM size_bytes ELSE capture_action_id IS
            NOT NULL OR source->>'kind' = 'discord' END),
    CONSTRAINT ck_attachment_drive_pair
        CHECK ((drive_subject IS NULL AND drive_file_id IS NULL) OR (length(drive_subject) <= 255
            AND drive_subject ~ '^[A-Za-z0-9_-]+$' AND length(drive_file_id) <= 255 AND
            drive_file_id ~ '^[A-Za-z0-9_-]+$') IS TRUE),
    CONSTRAINT ck_attachment_error
        CHECK (error IS NULL OR error IN
            ('NotFound','TooLarge','ProviderResponseTooLarge','SourceChanged','Unavailable','Pending','CaptureUnresolved','StorageConflict','Deleting','DeleteUnresolved','CacheCleanupFailed','Deleted')),
    CONSTRAINT ck_attachment_media_type
        CHECK (media_type IS NULL OR octet_length(media_type) <= 255),
    CONSTRAINT ck_attachment_source CHECK (jarvis_attachment_source_valid(source)),
    CONSTRAINT ck_attachment_source_key
        CHECK (source_key = jarvis_attachment_source_key(source)),
    CONSTRAINT ck_attachment_state
        CHECK ( CASE state WHEN 'staged' THEN filing_action_id IS NULL AND drive_file_id IS NULL
            AND verified_at IS NULL AND disposition IS NULL WHEN 'filing' THEN filing_action_id IS
            NOT NULL AND drive_file_id IS NULL AND verified_at IS NULL AND disposition IS NULL
            WHEN 'uncertain' THEN filing_action_id IS NOT NULL AND drive_file_id IS NULL AND
            verified_at IS NULL AND disposition IS NULL WHEN 'created' THEN filing_action_id IS
            NOT NULL AND drive_file_id IS NOT NULL AND verified_at IS NULL AND disposition IS NULL
            WHEN 'filed' THEN drive_file_id IS NOT NULL AND (filing_action_id IS NOT NULL OR
            stored_at IS NOT NULL) AND verified_at IS NOT NULL AND disposition IS NULL WHEN
            'unavailable' THEN verified_at IS NULL AND disposition IN
            ('historical_deleted','historical_failed','abandoned','abandoned_uncertain') ELSE
            false END IS TRUE )
);
CREATE INDEX ix_attachment_unfiled
    ON attachment (created_at, id) WHERE state IN ('staged', 'filing', 'uncertain', 'created');
CREATE UNIQUE INDEX uq_attachment_active_source
    ON attachment (source_key) WHERE state <> 'unavailable';

CREATE TABLE home_notice (
    id uuid NOT NULL,
    kind text NOT NULL,
    message_id uuid,
    action_id uuid,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    provider_id text,
    provider text,
    CONSTRAINT pk_home_notice PRIMARY KEY (id),
    CONSTRAINT uq_home_notice_action_id UNIQUE (action_id),
    CONSTRAINT uq_home_notice_message_id UNIQUE (message_id),
    CONSTRAINT fk_home_notice_action_id_action
        FOREIGN KEY (action_id) REFERENCES action(id),
    CONSTRAINT fk_home_notice_message_id_message
        FOREIGN KEY (message_id) REFERENCES message(id),
    CONSTRAINT ck_home_notice_provider
        CHECK ((provider IS NULL AND provider_id IS NULL AND kind IN ('reply', 'question')) OR
            (provider IS NOT NULL AND provider_id IS NOT NULL AND provider IN ('discord', 'fcm')
            AND (provider = 'discord' OR kind IN ('reply', 'question')))),
    CONSTRAINT ck_home_notice_target
        CHECK ((kind IN ('reply','question') AND message_id IS NOT NULL AND action_id IS NULL) OR
            (kind = 'approval' AND message_id IS NULL AND action_id IS NOT NULL))
);
CREATE INDEX ix_home_notice_pending
    ON home_notice (created_at, id) WHERE provider_id IS NULL;

CREATE TABLE workspace_block (
    id uuid NOT NULL,
    origin_kind text NOT NULL,
    origin_id uuid NOT NULL,
    product text NOT NULL,
    operation text NOT NULL,
    target_key text NOT NULL,
    reason text NOT NULL,
    remedy text NOT NULL,
    state text NOT NULL,
    grant_id uuid,
    operation_ref jsonb NOT NULL,
    verified_receipt jsonb,
    revision bigint NOT NULL DEFAULT 1,
    retry_at timestamptz,
    updated_at timestamptz NOT NULL,
    notice_anchor uuid,
    CONSTRAINT pk_workspace_block PRIMARY KEY (id),
    CONSTRAINT fk_workspace_block_id_message FOREIGN KEY (id) REFERENCES message(id),
    CONSTRAINT fk_workspace_block_notice_anchor_message
        FOREIGN KEY (notice_anchor) REFERENCES message(id),
    CONSTRAINT ck_workspace_block_origin_kind
        CHECK (origin_kind IN ('read','write','verification','source')),
    CONSTRAINT ck_workspace_block_product
        CHECK (product IN ('gmail','calendar','drive','docs')),
    CONSTRAINT ck_workspace_block_reason
        CHECK (reason IN
            ('consent_required','consent_expired','approval_busy','denied','rate_limited','temporary','grant_unavailable','scope_missing','policy_block','withheld','partial','screened','not_found','invalid_response','unsupported','uncertain','precondition_failed','source_changed','exhausted','target_observed','target_differs','label_still_present')),
    CONSTRAINT ck_workspace_block_ref CHECK (jsonb_typeof(operation_ref) = 'object'),
    CONSTRAINT ck_workspace_block_remedy
        CHECK (remedy IN ('wait','answer_google','reconnect','verify','none')),
    CONSTRAINT ck_workspace_block_revision CHECK (revision > 0),
    CONSTRAINT ck_workspace_block_state
        CHECK (state IN ('waiting','needs_owner','checking','resolved','denied','superseded')),
    CONSTRAINT ck_workspace_block_target
        CHECK (length(operation) > 0 AND length(target_key) > 0),
    CONSTRAINT ck_workspace_block_verified_receipt
        CHECK (verified_receipt IS NULL OR ((origin_kind = 'verification' AND state = 'resolved'
            AND reason = 'target_observed' AND jsonb_typeof(verified_receipt) = 'object' AND
            verified_receipt->>'verification' = 'verified' AND verified_receipt->>'action_id' =
            origin_id::text AND (grant_id IS NULL OR verified_receipt->>'grant_id' =
            grant_id::text)) IS TRUE))
);
CREATE UNIQUE INDEX uq_workspace_block_open_origin
    ON workspace_block (origin_kind, origin_id, product, operation, target_key) WHERE state IN
        ('waiting', 'needs_owner', 'checking');

CREATE TABLE memory_lane (
    machine text NOT NULL,
    account text NOT NULL,
    provider text NOT NULL,
    activated_at timestamptz NOT NULL,
    last_inventory_at timestamptz,
    CONSTRAINT pk_memory_lane PRIMARY KEY (machine, account),
    CONSTRAINT ck_memory_lane_account
        CHECK (account IN ('codex-personal', 'codex-work', 'codex-work2', 'claude-personal',
            'claude-work', 'claude-work2', 'jarvis')),
    CONSTRAINT ck_memory_lane_machine
        CHECK (machine IN ('macbook', 'arch', 'devbox', 'desktop')),
    CONSTRAINT ck_memory_lane_provider CHECK (provider IN ('codex', 'claude', 'jarvis'))
);

CREATE TABLE source_conversation (
    id uuid NOT NULL,
    provider text NOT NULL,
    native_id text NOT NULL,
    machine text,
    account text,
    relation text,
    parent_native_id text,
    working_directory text,
    captured_from timestamptz NOT NULL,
    capture_after_event_id text,
    checkpoint_event_id text,
    checkpoint_native_digest text,
    last_read_at timestamptz,
    capture_error text,
    capture_id uuid,
    baseline_error text,
    checkpoint_capture_digest text,
    worker_excluded boolean NOT NULL DEFAULT false,
    capture_generation bigint NOT NULL DEFAULT 0,
    CONSTRAINT pk_source_conversation PRIMARY KEY (id),
    CONSTRAINT uq_source_conversation_provider UNIQUE (provider, native_id),
    CONSTRAINT fk_source_conversation_machine_memory_lane
        FOREIGN KEY (machine, account) REFERENCES memory_lane(machine, account),
    CONSTRAINT ck_source_conversation_baseline_error
        CHECK (baseline_error IS NULL OR baseline_error IN ('unavailable', 'unsupported',
            'event_too_large', 'history_changed', 'activation_boundary_lost', 'source_conflict')),
    CONSTRAINT ck_source_conversation_capture_digest
        CHECK (checkpoint_capture_digest IS NULL OR (provider IN ('codex','claude') AND
            checkpoint_event_id IS NOT NULL AND checkpoint_capture_digest ~ '^[0-9a-f]{64}$')),
    CONSTRAINT ck_source_conversation_capture_error
        CHECK (capture_error IS NULL OR capture_error IN
            ('native_missing','unsupported','event_too_large','history_changed','activation_boundary_lost','source_conflict')),
    CONSTRAINT ck_source_conversation_capture_generation
        CHECK (capture_generation >= 0 AND (capture_generation = 0 OR (provider IN
            ('codex','claude') AND baseline_error IS NULL))),
    CONSTRAINT ck_source_conversation_checkpoint_pair
        CHECK ((checkpoint_event_id IS NULL) = (checkpoint_native_digest IS NULL)),
    CONSTRAINT ck_source_conversation_native_id
        CHECK (octet_length(native_id) BETWEEN 1 AND 256),
    CONSTRAINT ck_source_conversation_pending_baseline
        CHECK (baseline_error IS NULL OR (provider IN ('codex','claude') AND
            capture_after_event_id IS NULL AND checkpoint_event_id IS NULL AND
            checkpoint_native_digest IS NULL AND last_read_at IS NULL AND capture_error IS NULL)),
    CONSTRAINT ck_source_conversation_provider
        CHECK (provider IN ('codex', 'claude', 'jarvis', 'nexus')),
    CONSTRAINT ck_source_conversation_relation
        CHECK (relation IS NULL OR relation IN ('child', 'fork')),
    CONSTRAINT ck_source_conversation_source_variant
        CHECK ((provider = 'nexus' AND capture_id IS NOT NULL AND machine IS NULL AND account IS
            NULL AND relation IS NULL AND parent_native_id IS NULL AND working_directory IS NULL)
            OR (provider <> 'nexus' AND capture_id IS NULL AND machine IS NOT NULL AND account IS
            NOT NULL)),
    CONSTRAINT ck_source_conversation_worker_excluded
        CHECK (NOT worker_excluded OR provider IN ('codex','claude'))
);

CREATE TABLE source_record (
    id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    sequence bigint NOT NULL,
    native_event_id text NOT NULL,
    part integer NOT NULL,
    part_count integer NOT NULL,
    native_digest text NOT NULL,
    turn_id text,
    native_parent_id text,
    role text NOT NULL,
    kind text NOT NULL,
    attributes jsonb NOT NULL,
    text text NOT NULL,
    occurred_at timestamptz,
    received_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    embedding vector(1536),
    CONSTRAINT pk_source_record PRIMARY KEY (id),
    CONSTRAINT uq_source_record_native_part UNIQUE (conversation_id, native_event_id, part),
    CONSTRAINT uq_source_record_sequence UNIQUE (conversation_id, sequence),
    CONSTRAINT fk_source_record_conversation_id_source_conversation
        FOREIGN KEY (conversation_id) REFERENCES source_conversation(id),
    CONSTRAINT ck_source_record_attributes
        CHECK (jsonb_typeof(attributes) = 'object' AND octet_length(attributes::text) <= 8388608),
    CONSTRAINT ck_source_record_embedding_eligible
        CHECK (embedding IS NULL OR (kind = 'text' AND role IN ('owner','assistant','peer'))),
    CONSTRAINT ck_source_record_kind
        CHECK (kind IN
            ('text','tool_call','tool_result','attachment','context','memory_reference','gap','revision')),
    CONSTRAINT ck_source_record_part
        CHECK (sequence >= 0 AND part >= 0 AND part < part_count),
    CONSTRAINT ck_source_record_part_bytes CHECK (octet_length(text) <= 8000),
    CONSTRAINT ck_source_record_role
        CHECK (role IN ('owner','assistant','peer','tool','host','unknown'))
);
CREATE INDEX ix_source_record_recent_owner
    ON source_record (occurred_at DESC NULLS LAST, received_at DESC, conversation_id, sequence
        DESC) WHERE role = 'owner' AND kind = 'text' AND part = 0;
CREATE INDEX ix_source_record_search_english
    ON source_record USING gin (to_tsvector('english'::regconfig, text));
CREATE INDEX ix_source_record_search_simple
    ON source_record USING gin (to_tsvector('simple'::regconfig, text));

CREATE TABLE memory_retired_source_record (
    id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    native_event_id text NOT NULL,
    part integer NOT NULL,
    CONSTRAINT memory_retired_source_record_pkey PRIMARY KEY (id),
    CONSTRAINT memory_retired_source_record_conversation_id_native_event_i_key
        UNIQUE (conversation_id, native_event_id, part),
    CONSTRAINT memory_retired_source_record_conversation_id_fkey
        FOREIGN KEY (conversation_id) REFERENCES source_conversation(id),
    CONSTRAINT memory_retired_source_record_part_check CHECK (part >= 0)
);

CREATE TABLE memory_leaf (
    position bigserial,
    source_record_id uuid,
    note_id uuid,
    CONSTRAINT pk_memory_leaf PRIMARY KEY ("position"),
    CONSTRAINT uq_memory_leaf_note_id UNIQUE (note_id),
    CONSTRAINT uq_memory_leaf_source_record_id UNIQUE (source_record_id),
    CONSTRAINT fk_memory_leaf_source_record_id_source_record
        FOREIGN KEY (source_record_id) REFERENCES source_record(id),
    CONSTRAINT ck_memory_leaf_one_original
        CHECK ((source_record_id IS NULL) <> (note_id IS NULL)),
    CONSTRAINT ck_memory_leaf_position CHECK (position >= 0)
);
CREATE INDEX ix_memory_leaf_source
    ON memory_leaf (source_record_id);

CREATE TABLE memory_log (
    id uuid NOT NULL,
    text text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    embedding vector(1536),
    agent_submission jsonb,
    synthesis jsonb,
    CONSTRAINT pk_memory_log PRIMARY KEY (id),
    CONSTRAINT ck_memory_log_provenance_variant
        CHECK (NOT (agent_submission IS NOT NULL AND synthesis IS NOT NULL)),
    CONSTRAINT ck_memory_log_text_nonempty CHECK (length(text) > 0)
);
CREATE INDEX ix_memory_log_search_english
    ON memory_log USING gin (to_tsvector('english'::regconfig, text));
CREATE INDEX ix_memory_log_search_simple
    ON memory_log USING gin (to_tsvector('simple'::regconfig, text));

CREATE TABLE memory_summary (
    id uuid NOT NULL,
    text text NOT NULL,
    source_memory_ids uuid[] NOT NULL,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    embedding vector(1536),
    CONSTRAINT pk_memory_summary PRIMARY KEY (id),
    CONSTRAINT ck_memory_summary_source_memory_ids_nonempty
        CHECK (cardinality(source_memory_ids) > 0),
    CONSTRAINT ck_memory_summary_text_nonempty CHECK (length(text) > 0)
);
CREATE INDEX ix_memory_summary_search_english
    ON memory_summary USING gin (to_tsvector('english'::regconfig, text));
CREATE INDEX ix_memory_summary_search_simple
    ON memory_summary USING gin (to_tsvector('simple'::regconfig, text));
CREATE UNIQUE INDEX uq_memory_summary_source_memory_ids
    ON memory_summary (source_memory_ids);

CREATE TABLE memory_node (
    level integer NOT NULL,
    node_index bigint NOT NULL,
    text text NOT NULL,
    CONSTRAINT pk_memory_node PRIMARY KEY (level, node_index),
    CONSTRAINT ck_memory_node_geometry CHECK (level BETWEEN 0 AND 62 AND node_index >= 0),
    CONSTRAINT ck_memory_node_text
        CHECK (length(btrim(text)) > 0 AND octet_length(text) <= 2048)
);

CREATE TABLE memory_state (
    id serial,
    leaf_count bigint NOT NULL DEFAULT 0,
    view_through bigint NOT NULL DEFAULT 0,
    main_parts jsonb NOT NULL DEFAULT '[]'::jsonb,
    compact_parts jsonb NOT NULL DEFAULT '[]'::jsonb,
    main_shrinking boolean NOT NULL DEFAULT false,
    compact_shrinking boolean NOT NULL DEFAULT false,
    compaction_error jsonb,
    dream_through bigint NOT NULL DEFAULT 0,
    last_nightly_attempt_at timestamptz,
    CONSTRAINT pk_memory_state PRIMARY KEY (id),
    CONSTRAINT ck_memory_state_frontiers
        CHECK (jsonb_typeof(main_parts) = 'array' AND jsonb_typeof(compact_parts) = 'array'),
    CONSTRAINT ck_memory_state_progress
        CHECK (0 <= view_through AND view_through <= leaf_count AND 0 <= dream_through AND
            dream_through <= leaf_count),
    CONSTRAINT ck_memory_state_singleton CHECK (id = 1)
);

ALTER TABLE native_invocation ADD CONSTRAINT fk_native_invocation_action_id_action
    FOREIGN KEY (action_id) REFERENCES action(id) ON DELETE RESTRICT;
ALTER TABLE native_invocation ADD CONSTRAINT fk_native_invocation_read_position_read_position
    FOREIGN KEY (read_position) REFERENCES read_position("position") ON DELETE RESTRICT;
ALTER TABLE memory_leaf ADD CONSTRAINT fk_memory_leaf_note_id_memory_log
    FOREIGN KEY (note_id) REFERENCES memory_log(id);

CREATE FUNCTION jarvis_guard_message_cause()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
      BEGIN
        IF NEW.parent_request_id IS DISTINCT FROM OLD.parent_request_id
          OR NEW.trace->'action_id' IS DISTINCT FROM OLD.trace->'action_id'
          OR NEW.trace->'observed_at' IS DISTINCT FROM OLD.trace->'observed_at'
          OR NEW.trace->'attachment_manifest' IS DISTINCT FROM
             OLD.trace->'attachment_manifest' THEN
          RAISE EXCEPTION 'message cause and observation identity are immutable';
        END IF;
        RETURN NEW;
      END $function$;

CREATE TRIGGER message_cause
    BEFORE UPDATE ON message
    FOR EACH ROW EXECUTE FUNCTION jarvis_guard_message_cause();

CREATE FUNCTION jarvis_guard_action_identity()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
        BEGIN
          IF NEW.tool_name IS DISTINCT FROM OLD.tool_name
             OR NEW.arguments IS DISTINCT FROM OLD.arguments
             OR NEW.execution_contract IS DISTINCT FROM OLD.execution_contract
             OR NEW.origin_message_id IS DISTINCT FROM OLD.origin_message_id THEN
            RAISE EXCEPTION 'action identity fields are immutable';
          END IF;
          RETURN NEW;
        END;
        $function$;

CREATE TRIGGER action_identity_immutable
    BEFORE UPDATE ON action
    FOR EACH ROW EXECUTE FUNCTION jarvis_guard_action_identity();

CREATE FUNCTION jarvis_guard_attachment()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'attachment attribution is permanent';
            ELSIF TG_OP = 'INSERT' THEN
                IF NEW.state <> 'staged' OR NEW.source->>'kind' <> 'web'
                    OR NEW.prior_put_entered_at IS NOT NULL OR NEW.stored_at IS NOT NULL
                    OR NEW.deleted_at IS NOT NULL OR NEW.delete_action_id IS NOT NULL
                    OR NEW.error IS NOT NULL THEN
                    RAISE EXCEPTION 'new attachments must be staged owner submissions';
                END IF;
                RETURN NEW;
            END IF;
            IF (to_jsonb(NEW) - ARRAY['state','drive_subject','drive_file_id',
                    'filing_action_id','verified_at','disposition']) IS DISTINCT FROM
               (to_jsonb(OLD) - ARRAY['state','drive_subject','drive_file_id',
                    'filing_action_id','verified_at','disposition'])
                OR (OLD.drive_file_id IS NOT NULL AND
                    (NEW.drive_subject,NEW.drive_file_id) IS DISTINCT FROM
                    (OLD.drive_subject,OLD.drive_file_id))
                OR (OLD.filing_action_id IS NOT NULL AND NEW.state <> 'staged'
                    AND NEW.filing_action_id IS DISTINCT FROM OLD.filing_action_id)
                OR OLD.state IN ('filed','unavailable') THEN
                RAISE EXCEPTION 'attachment provenance is immutable';
            END IF;
            IF NOT (CASE OLD.state
                WHEN 'staged' THEN NEW.state IN ('filing','unavailable')
                WHEN 'filing' THEN NEW.state IN
                    ('staged','uncertain','created','unavailable')
                WHEN 'uncertain' THEN NEW.state = 'unavailable'
                WHEN 'created' THEN NEW.state IN ('filed','unavailable')
                ELSE false END) THEN
                RAISE EXCEPTION 'invalid attachment state transition';
            END IF;
            IF OLD.state = 'filing' AND NEW.state = 'staged' AND NOT EXISTS (
                SELECT FROM action WHERE id=OLD.filing_action_id
                   AND (
                    (status IN ('failed','cancelled') AND attempts=0)
                    OR (status='failed' AND result->>'type'='Failure'
                        AND result #>> '{error,type}'='WorkspaceWriteFailure'
                        AND result #> '{error,known_no_effect}'=to_jsonb(true))
                   )
            ) THEN
                RAISE EXCEPTION 'filing action non-entry is not proved';
            END IF;
            RETURN NEW;
        END $function$;

CREATE TRIGGER attachment_facts
    BEFORE INSERT OR DELETE OR UPDATE ON attachment
    FOR EACH ROW EXECUTE FUNCTION jarvis_guard_attachment();

CREATE FUNCTION jarvis_guard_memory_eligibility()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
      BEGIN
        IF NEW.memory_admitted IS DISTINCT FROM OLD.memory_admitted THEN
          RAISE EXCEPTION 'memory publication eligibility is immutable';
        END IF;
        RETURN NEW;
      END $function$;

CREATE TRIGGER message_memory_eligibility
    BEFORE UPDATE ON message
    FOR EACH ROW EXECUTE FUNCTION jarvis_guard_memory_eligibility();
CREATE TRIGGER attempt_memory_eligibility
    BEFORE UPDATE ON native_attempt
    FOR EACH ROW EXECUTE FUNCTION jarvis_guard_memory_eligibility();

CREATE FUNCTION jarvis_guard_memory_log()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
        BEGIN
          IF TG_OP IN ('DELETE', 'TRUNCATE') THEN
            RAISE EXCEPTION 'memory_log rows are append-only';
          END IF;
          IF NEW.id IS DISTINCT FROM OLD.id
             OR NEW.text IS DISTINCT FROM OLD.text
             OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
            RAISE EXCEPTION 'memory_log canonical fields are immutable';
          END IF;
          RETURN NEW;
        END;
        $function$;

CREATE TRIGGER memory_log_append_only
    BEFORE DELETE OR UPDATE ON memory_log
    FOR EACH ROW EXECUTE FUNCTION jarvis_guard_memory_log();
CREATE TRIGGER memory_log_no_truncate
    BEFORE TRUNCATE ON memory_log
    FOR EACH STATEMENT EXECUTE FUNCTION jarvis_guard_memory_log();

CREATE FUNCTION jarvis_guard_memory_summary()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
        BEGIN
          IF TG_OP = 'TRUNCATE' THEN
            RAISE EXCEPTION 'memory_summary cannot be truncated';
          END IF;
          IF TG_OP = 'UPDATE'
             AND (NEW.id IS DISTINCT FROM OLD.id
                  OR NEW.text IS DISTINCT FROM OLD.text
                  OR NEW.source_memory_ids IS DISTINCT FROM OLD.source_memory_ids
                  OR NEW.created_at IS DISTINCT FROM OLD.created_at) THEN
            RAISE EXCEPTION 'memory_summary canonical fields are immutable';
          END IF;
          IF TG_OP IN ('INSERT', 'UPDATE') THEN
            IF array_position(NEW.source_memory_ids, NULL) IS NOT NULL
               OR cardinality(NEW.source_memory_ids) <>
                  (
                    SELECT count(DISTINCT source.id)
                    FROM unnest(NEW.source_memory_ids) AS source(id)
                  )
               OR NEW.source_memory_ids IS DISTINCT FROM
                  (
                    SELECT array_agg(source.id ORDER BY source.id)
                    FROM unnest(NEW.source_memory_ids) AS source(id)
                  )
               OR EXISTS (
                    SELECT 1
                    FROM unnest(NEW.source_memory_ids) AS source(id)
                    WHERE NOT EXISTS (
                      SELECT 1 FROM memory_log AS raw WHERE raw.id = source.id
                    )
                  )
               OR EXISTS (
                    SELECT 1
                    FROM unnest(NEW.source_memory_ids) AS source(id)
                    JOIN memory_summary AS nested ON nested.id = source.id
                  ) THEN
              RAISE EXCEPTION 'memory_summary lineage must contain unique raw IDs';
            END IF;
          END IF;
          RETURN NEW;
        END;
        $function$;

CREATE TRIGGER memory_summary_canonical
    BEFORE INSERT OR UPDATE ON memory_summary
    FOR EACH ROW EXECUTE FUNCTION jarvis_guard_memory_summary();
CREATE TRIGGER memory_summary_no_truncate
    BEFORE TRUNCATE ON memory_summary
    FOR EACH STATEMENT EXECUTE FUNCTION jarvis_guard_memory_summary();

CREATE FUNCTION memory_guard_original()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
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
            ELSIF OLD.provider IN ('codex','claude') AND NEW IS DISTINCT FROM OLD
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
        END $function$;

CREATE TRIGGER memory_lane_universal_guard
    BEFORE INSERT OR DELETE OR UPDATE ON memory_lane
    FOR EACH ROW EXECUTE FUNCTION memory_guard_original();
CREATE TRIGGER memory_lane_universal_no_truncate
    BEFORE TRUNCATE ON memory_lane
    FOR EACH STATEMENT EXECUTE FUNCTION memory_guard_original();
CREATE TRIGGER memory_leaf_universal_guard
    BEFORE INSERT OR DELETE OR UPDATE ON memory_leaf
    FOR EACH ROW EXECUTE FUNCTION memory_guard_original();
CREATE TRIGGER memory_leaf_universal_no_truncate
    BEFORE TRUNCATE ON memory_leaf
    FOR EACH STATEMENT EXECUTE FUNCTION memory_guard_original();
CREATE TRIGGER memory_log_universal_guard
    BEFORE INSERT OR DELETE OR UPDATE ON memory_log
    FOR EACH ROW EXECUTE FUNCTION memory_guard_original();
CREATE TRIGGER memory_log_universal_no_truncate
    BEFORE TRUNCATE ON memory_log
    FOR EACH STATEMENT EXECUTE FUNCTION memory_guard_original();
CREATE TRIGGER source_conversation_universal_guard
    BEFORE INSERT OR DELETE OR UPDATE ON source_conversation
    FOR EACH ROW EXECUTE FUNCTION memory_guard_original();
CREATE TRIGGER source_conversation_universal_no_truncate
    BEFORE TRUNCATE ON source_conversation
    FOR EACH STATEMENT EXECUTE FUNCTION memory_guard_original();
CREATE TRIGGER source_record_universal_guard
    BEFORE INSERT OR DELETE OR UPDATE ON source_record
    FOR EACH ROW EXECUTE FUNCTION memory_guard_original();
CREATE TRIGGER source_record_universal_no_truncate
    BEFORE TRUNCATE ON source_record
    FOR EACH STATEMENT EXECUTE FUNCTION memory_guard_original();

CREATE FUNCTION memory_reject_retired_source()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
        BEGIN
            IF EXISTS(SELECT FROM public.memory_retired_source_record t
                      WHERE t.id=NEW.id OR (t.conversation_id,t.native_event_id)
                      =(NEW.conversation_id,NEW.native_event_id)) THEN
                RAISE EXCEPTION 'retired source identity'
                    USING ERRCODE='23505', CONSTRAINT='retired_source_identity';
            END IF;
            RETURN NEW;
        END $function$;

CREATE TRIGGER source_record_reject_retired
    BEFORE INSERT ON source_record
    FOR EACH ROW EXECUTE FUNCTION memory_reject_retired_source();

-- runtime and memory services share reads. their write privileges are independent.
GRANT USAGE ON SCHEMA public TO jarvis_runtime, jarvis_memory;
GRANT USAGE, SELECT ON SEQUENCE message_control_sequence TO jarvis_runtime;
GRANT INSERT, SELECT ON
    action, agy_permission_receipt, attachment, home_notice, memory_lane, memory_leaf, message,
        native_attempt, native_input_delivery, native_invocation, owner_shown, read_position,
        source_conversation, workspace_block
    TO jarvis_runtime;
GRANT INSERT, SELECT, UPDATE ON
    agy_chat_turn, agy_session_binding, agy_tool_call, gmail_usage, mail_editor_operation
    TO jarvis_runtime;
GRANT SELECT ON
    alembic_version, memory_log, memory_retired_source_record, memory_summary, owner_chat_route,
        source_record
    TO jarvis_runtime;
GRANT DELETE, INSERT, SELECT, UPDATE ON
    event_cursor, work
    TO jarvis_runtime;
GRANT DELETE, INSERT, SELECT, TRUNCATE, UPDATE ON
    memory_node
    TO jarvis_runtime;
GRANT SELECT, UPDATE ON
    memory_state
    TO jarvis_runtime;
GRANT DELETE, INSERT, SELECT ON
    model_decision
    TO jarvis_runtime;
GRANT UPDATE (
    status, attempts, approval_message_id, decided_at, completed_at, result
) ON action TO jarvis_runtime;
GRANT UPDATE (
    state, drive_subject, drive_file_id, filing_action_id, verified_at, disposition
) ON attachment TO jarvis_runtime;
GRANT UPDATE (
    provider_id, provider
) ON home_notice TO jarvis_runtime;
GRANT UPDATE (
    last_inventory_at
) ON memory_lane TO jarvis_runtime;
GRANT INSERT (
    id, text, agent_submission, synthesis
) ON memory_log TO jarvis_runtime;
GRANT UPDATE (
    processed_at, processing_attempts, processing_parked_at, trace, request_state, wait_reason,
        control_kind, control_sequence, control_targets, native_retry_after
) ON message TO jarvis_runtime;
GRANT UPDATE (
    terminal, host_evidence, completed_at, submission
) ON model_decision TO jarvis_runtime;
GRANT UPDATE (
    native_binding, submission_evidence, local_outcome, terminal, product_outcome, fenced_at,
        terminal_at, recovery_pending, stock_observations_pending
) ON native_attempt TO jarvis_runtime;
GRANT UPDATE (
    state, provider_evidence, updated_at
) ON native_input_delivery TO jarvis_runtime;
GRANT UPDATE (
    read_position, action_id, reply_receipt, reply_recorded_at
) ON native_invocation TO jarvis_runtime;
GRANT UPDATE (
    state, reservation, result, settlement, updated_at
) ON read_position TO jarvis_runtime;
GRANT UPDATE (
    captured_from, capture_after_event_id, checkpoint_event_id, checkpoint_native_digest,
        last_read_at, capture_error, baseline_error
) ON source_conversation TO jarvis_runtime;
GRANT INSERT (
    id, conversation_id, sequence, native_event_id, part, part_count, native_digest, turn_id,
        native_parent_id, role, kind, attributes, text, occurred_at, received_at
) ON source_record TO jarvis_runtime;
GRANT UPDATE (
    reason, remedy, state, grant_id, operation_ref, verified_receipt, revision, retry_at,
        updated_at, notice_anchor
) ON workspace_block TO jarvis_runtime;
GRANT SELECT ON
    alembic_version, memory_log, memory_node, memory_retired_source_record, memory_state,
        memory_summary, source_record
    TO jarvis_memory;
GRANT INSERT, SELECT ON
    memory_lane, memory_leaf, source_conversation
    TO jarvis_memory;
GRANT UPDATE (
    last_inventory_at
) ON memory_lane TO jarvis_memory;
GRANT INSERT (
    id, text, agent_submission
) ON memory_log TO jarvis_memory;
GRANT UPDATE (
    embedding
) ON memory_log TO jarvis_memory;
GRANT UPDATE (
    leaf_count
) ON memory_state TO jarvis_memory;
GRANT UPDATE (
    embedding
) ON memory_summary TO jarvis_memory;
GRANT UPDATE (
    captured_from, capture_after_event_id, checkpoint_event_id, checkpoint_native_digest,
        last_read_at, capture_error, baseline_error, checkpoint_capture_digest, worker_excluded,
        capture_generation
) ON source_conversation TO jarvis_memory;
GRANT INSERT (
    id, conversation_id, sequence, native_event_id, part, part_count, native_digest, turn_id,
        native_parent_id, role, kind, attributes, text, occurred_at, received_at
) ON source_record TO jarvis_memory;
GRANT UPDATE (
    embedding
) ON source_record TO jarvis_memory;

INSERT INTO memory_state (id) VALUES (1);
