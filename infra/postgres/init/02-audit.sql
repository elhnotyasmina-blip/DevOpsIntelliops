-- =============================================================================
-- Journal d'audit NON MODIFIABLE (garde-fou "Tout tracer" du sujet).
--
--   schema audit, proprietaire : l'administrateur (pas les applications)
--   backend, agents : INSERT + SELECT uniquement (jamais UPDATE ni DELETE)
--   trigger        : refuse toute modification, meme pour l'administrateur par erreur
--   chainage       : chaque ligne contient l'empreinte de la precedente ;
--                    audit.verify_chain() detecte toute ligne modifiee
--
-- Execute automatiquement a la 1re initialisation du volume (apres 01-roles-schemas.sh).
-- Idempotent : rejouable sur un volume existant (voir README, "make db-init").
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS audit;

CREATE TABLE IF NOT EXISTS audit.audit_logs (
    id           bigserial    PRIMARY KEY,
    occurred_at  timestamptz  NOT NULL DEFAULT now(),
    actor_type   varchar(10)  NOT NULL CHECK (actor_type IN ('user', 'agent', 'system')),
    actor_id     varchar(100),
    action       varchar(100) NOT NULL,
    subject_type varchar(50),
    subject_id   varchar(50),
    details      jsonb        NOT NULL DEFAULT '{}'::jsonb,
    ip           inet,
    prev_hash    char(64),
    hash         char(64)     NOT NULL
);

CREATE INDEX IF NOT EXISTS audit_logs_occurred_at_idx ON audit.audit_logs (occurred_at);
CREATE INDEX IF NOT EXISTS audit_logs_subject_idx ON audit.audit_logs (subject_type, subject_id);

-- Empreinte d'une ligne : son contenu + l'empreinte de la ligne precedente
-- Date en UTC : l'empreinte ne depend pas du fuseau horaire de la session
CREATE OR REPLACE FUNCTION audit.row_hash(r audit.audit_logs) RETURNS char(64)
LANGUAGE sql STABLE AS $$
    SELECT encode(sha256(convert_to(concat_ws('|',
        coalesce(r.prev_hash, ''),
        to_char(r.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
        r.actor_type, coalesce(r.actor_id, ''),
        r.action, coalesce(r.subject_type, ''), coalesce(r.subject_id, ''), r.details::text,
        coalesce(r.ip::text, '')
    ), 'UTF8')), 'hex')
$$;

-- Avant chaque insertion : chaine la ligne a la precedente
CREATE OR REPLACE FUNCTION audit.chain_insert() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    -- Un seul ajout a la fois : deux insertions simultanees ne peuvent pas prendre le meme maillon
    PERFORM pg_advisory_xact_lock(hashtext('audit.audit_logs'));
    NEW.occurred_at := coalesce(NEW.occurred_at, now());
    SELECT hash INTO NEW.prev_hash FROM audit.audit_logs ORDER BY id DESC LIMIT 1;
    NEW.hash := audit.row_hash(NEW);
    RETURN NEW;
END
$$;

-- Toute modification ou suppression est refusee
CREATE OR REPLACE FUNCTION audit.forbid_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit.audit_logs est en ajout seul : % interdit', TG_OP;
END
$$;

DROP TRIGGER IF EXISTS audit_logs_chain ON audit.audit_logs;
CREATE TRIGGER audit_logs_chain BEFORE INSERT ON audit.audit_logs
    FOR EACH ROW EXECUTE FUNCTION audit.chain_insert();

DROP TRIGGER IF EXISTS audit_logs_no_change ON audit.audit_logs;
CREATE TRIGGER audit_logs_no_change BEFORE UPDATE OR DELETE ON audit.audit_logs
    FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();

DROP TRIGGER IF EXISTS audit_logs_no_truncate ON audit.audit_logs;
CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON audit.audit_logs
    FOR EACH STATEMENT EXECUTE FUNCTION audit.forbid_change();

-- Verification : renvoie les lignes dont l'empreinte ou le chainage ne correspond plus
CREATE OR REPLACE FUNCTION audit.verify_chain()
RETURNS TABLE (id bigint, problem text)
LANGUAGE sql STABLE AS $$
    SELECT a.id,
           CASE WHEN a.hash <> audit.row_hash(a) THEN 'contenu modifie'
                ELSE 'chainage rompu' END
    FROM audit.audit_logs a
    WHERE a.hash <> audit.row_hash(a)
       OR a.prev_hash IS DISTINCT FROM (
            SELECT b.hash FROM audit.audit_logs b WHERE b.id < a.id ORDER BY b.id DESC LIMIT 1
          )
$$;

-- Droits : ajouter et lire, rien d'autre
REVOKE ALL ON SCHEMA audit FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA audit FROM PUBLIC;
GRANT USAGE ON SCHEMA audit TO backend, agents;
GRANT SELECT, INSERT ON audit.audit_logs TO backend, agents;
GRANT USAGE ON SEQUENCE audit.audit_logs_id_seq TO backend, agents;
GRANT EXECUTE ON FUNCTION audit.verify_chain() TO backend, agents;
