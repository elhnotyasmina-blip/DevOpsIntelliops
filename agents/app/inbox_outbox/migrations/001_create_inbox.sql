-- Table de reception durable des evenements DevSecOps.

CREATE TABLE IF NOT EXISTS agents.inbox (
    id UUID PRIMARY KEY,
    source VARCHAR(30) NOT NULL,
    dedup_key VARCHAR(256) NOT NULL,
    payload JSONB NOT NULL,
    secret_redacted BOOLEAN NOT NULL DEFAULT FALSE,
    trace_id UUID NOT NULL,

    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,

    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    locked_until TIMESTAMPTZ,
    lock_token UUID,
    processed_at TIMESTAMPTZ,
    last_error TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT inbox_source_dedup_unique
        UNIQUE (source, dedup_key),

    CONSTRAINT inbox_status_check
        CHECK (
            status IN (
                'PENDING',
                'PROCESSING',
                'PROCESSED',
                'RETRY',
                'DEAD'
            )
        ),

    CONSTRAINT inbox_attempts_check
        CHECK (
            attempts >= 0
            AND max_attempts > 0
            AND attempts <= max_attempts
        ),

    CONSTRAINT inbox_payload_check
        CHECK (jsonb_typeof(payload) = 'object'),

    CONSTRAINT inbox_lock_check
        CHECK (
            (
                status = 'PROCESSING'
                AND locked_until IS NOT NULL
                AND lock_token IS NOT NULL
            )
            OR
            (
                status <> 'PROCESSING'
                AND locked_until IS NULL
                AND lock_token IS NULL
            )
        ),

    CONSTRAINT inbox_processed_check
        CHECK (
            (status = 'PROCESSED' AND processed_at IS NOT NULL)
            OR
            (status <> 'PROCESSED' AND processed_at IS NULL)
        )
);

CREATE INDEX IF NOT EXISTS idx_inbox_available
    ON agents.inbox (available_at, received_at, id)
    WHERE status IN ('PENDING', 'RETRY');

CREATE INDEX IF NOT EXISTS idx_inbox_expired_locks
    ON agents.inbox (locked_until)
    WHERE status = 'PROCESSING';
