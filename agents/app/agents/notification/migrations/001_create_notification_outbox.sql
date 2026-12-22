-- Outbox durable des notifications de l'Agent 3.
-- Stockage des messages F avant transmission vers Laravel.

CREATE TABLE IF NOT EXISTS agents.notification_outbox (
    id UUID PRIMARY KEY,

    payload JSONB NOT NULL,

    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',

    attempts BIGINT NOT NULL DEFAULT 0,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    locked_until TIMESTAMPTZ,

    lock_token UUID,

    last_error VARCHAR(50),

    last_http_status INTEGER,

    -- Validation des états possibles.
    CONSTRAINT notification_outbox_status_check
        CHECK (
            status IN (
                'PENDING',
                'PROCESSING',
                'RETRY',
                'REJECTED',
                'BLOCKED'
            )
        ),

    -- Validation du contenu JSON.
    CONSTRAINT notification_outbox_payload_check
        CHECK (
            jsonb_typeof(payload) = 'object'
        ),

    -- L'identifiant du Message F doit correspondre
    -- à la clé primaire de l'Outbox.
    CONSTRAINT notification_outbox_payload_id_check
        CHECK (
            payload ? 'id'
            AND jsonb_typeof(payload -> 'id') = 'string'
            AND payload ->> 'id' = id::text
        ),

    -- Validation du compteur de transmission.
    CONSTRAINT notification_outbox_attempts_check
        CHECK (
            attempts >= 0
            AND (
                status <> 'PENDING'
                OR attempts = 0
            )
            AND (
                status <> 'PROCESSING'
                OR attempts >= 1
            )
        ),

    -- Un message PROCESSING doit posséder un verrou.
    CONSTRAINT notification_outbox_lock_check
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

    -- Cohérence des dates.
    CONSTRAINT notification_outbox_dates_check
        CHECK (
            updated_at >= created_at
        ),

    -- Codes d'erreur autorisés.
    CONSTRAINT notification_outbox_error_code_check
        CHECK (
            last_error IS NULL
            OR last_error IN (
                'BACKEND_UNAVAILABLE',
                'NETWORK_ERROR',
                'AUTHENTICATION_ERROR',
                'IDEMPOTENCY_CONFLICT',
                'VALIDATION_ERROR',
                'UNEXPECTED_RESPONSE',
                'AUTH_PROVIDER_ERROR'
            )
        ),

    -- Un message PENDING ne doit pas contenir d'erreur.
    CONSTRAINT notification_outbox_pending_error_check
        CHECK (
            status <> 'PENDING'
            OR last_error IS NULL
        ),

    -- Les états d'erreur exigent un code normalisé.
    CONSTRAINT notification_outbox_error_status_check
        CHECK (
            status NOT IN (
                'RETRY',
                'REJECTED',
                'BLOCKED'
            )
            OR last_error IS NOT NULL
        ),

    -- Validation des codes HTTP.
    CONSTRAINT notification_outbox_http_status_check
        CHECK (
            last_http_status IS NULL
            OR (
                last_http_status BETWEEN 100 AND 599
                AND last_error IS NOT NULL
            )
        )
);


-- Index des messages prêts à être traités.
CREATE INDEX IF NOT EXISTS idx_notification_outbox_available
    ON agents.notification_outbox (
        available_at,
        created_at,
        id
    )
    WHERE status IN ('PENDING', 'RETRY');


-- Index pour récupérer les réservations expirées.
CREATE INDEX IF NOT EXISTS idx_notification_outbox_expired_locks
    ON agents.notification_outbox (
        locked_until
    )
    WHERE status = 'PROCESSING';