-- =============================================================================
-- Journal d'audit NON MODIFIABLE (garde-fou "Tout tracer" du sujet).
--
--   schema audit, proprietaire : l'administrateur (pas les applications)
--   backend  : INSERT + SELECT uniquement (jamais UPDATE ni DELETE)
--   agents   : AUCUN droit. Le backend audite chaque message recu d'un agent
--              (contrat d'echange) : un agent piege ne peut pas ecrire de fausse ligne
--   trigger  : refuse toute modification, meme pour l'administrateur par erreur
--   chainage : chaque ligne contient l'empreinte de la precedente ;
--              audit.verify_chain() detecte toute ligne modifiee ou supprimee
--   numero et date de chaque ligne : fixes par PostgreSQL, jamais par l'application
--
-- Execute automatiquement a la 1re initialisation du volume (apres 01-roles-schemas.sh).
-- Idempotent : rejouable sur un volume existant (voir README, "make db-init").
-- Tests : infra/postgres/tests/audit_test.sh ("make test-db").
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS audit;

CREATE TABLE IF NOT EXISTS audit.audit_logs (
    id           bigserial    PRIMARY KEY,
    occurred_at  timestamptz  NOT NULL DEFAULT now(),
    actor_type   varchar(10)  NOT NULL,
    actor_id     varchar(100),
    action       varchar(100) NOT NULL,
    subject_type varchar(50),
    subject_id   varchar(50),
    details      jsonb        NOT NULL DEFAULT '{}'::jsonb,
    ip           inet,
    prev_hash    char(64),
    hash         char(64)     NOT NULL
);

-- Le numero est donne par le trigger, apres le verrou (voir chain_insert) : pas de valeur
-- par defaut, sinon chaque ligne consommerait deux numeros (un trou ressemble a une suppression)
ALTER TABLE audit.audit_logs ALTER COLUMN id DROP DEFAULT;

-- Type d'acteur en MAJUSCULES, comme toutes les valeurs fixes du projet (contrat d'echange,
-- section 3). Les premieres versions acceptaient 'user', 'agent', 'system' : les lignes deja
-- ecrites ne se modifient pas, la regle ne s'applique qu'aux nouvelles lignes (NOT VALID).
ALTER TABLE audit.audit_logs DROP CONSTRAINT IF EXISTS audit_logs_actor_type_check;
ALTER TABLE audit.audit_logs ADD CONSTRAINT audit_logs_actor_type_check
    CHECK (actor_type IN ('USER', 'AGENT', 'SYSTEM')) NOT VALID;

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
    -- Un seul ajout a la fois (verrou garde jusqu'a la fin de la transaction) :
    -- deux insertions simultanees ne peuvent pas prendre le meme maillon
    PERFORM pg_advisory_xact_lock(hashtext('audit.audit_logs'));
    -- Numero pris APRES le verrou : l'ordre des numeros est celui de la chaine.
    -- (Le numero par defaut est tire avant le verrou : une transaction qui ajoute
    -- deux lignes pendant qu'une autre attend croiserait les maillons.)
    NEW.id := nextval('audit.audit_logs_id_seq');
    -- Date fixee par PostgreSQL : l'application ne peut pas antidater une ligne
    NEW.occurred_at := now();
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

-- Verification : renvoie les lignes dont l'empreinte ou le chainage ne correspond plus.
-- Une seule lecture de la table (lag) : la ligne precedente de chaque ligne, dans l'ordre des numeros.
CREATE OR REPLACE FUNCTION audit.verify_chain()
RETURNS TABLE (id bigint, problem text)
LANGUAGE sql STABLE AS $$
    SELECT c.id,
           CASE WHEN c.hash <> c.expected_hash THEN 'contenu modifie'
                ELSE 'chainage rompu' END
    FROM (
        SELECT a.id, a.hash, a.prev_hash,
               audit.row_hash(a) AS expected_hash,
               lag(a.hash) OVER (ORDER BY a.id) AS previous_hash
        FROM audit.audit_logs a
    ) c
    WHERE c.hash <> c.expected_hash
       OR c.prev_hash IS DISTINCT FROM c.previous_hash
    ORDER BY c.id
$$;

-- Droits : le backend ajoute et lit, rien d'autre. Les agents : rien.
REVOKE ALL ON SCHEMA audit FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA audit FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA audit FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA audit FROM PUBLIC;
-- Volumes crees avant cette version : les agents avaient INSERT + SELECT
REVOKE ALL ON SCHEMA audit FROM agents;
REVOKE ALL ON ALL TABLES IN SCHEMA audit FROM agents;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA audit FROM agents;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA audit FROM agents;

GRANT USAGE ON SCHEMA audit TO backend;
GRANT SELECT, INSERT ON audit.audit_logs TO backend;
-- nextval() dans le trigger s'execute avec les droits de celui qui insere
GRANT USAGE ON SEQUENCE audit.audit_logs_id_seq TO backend;
-- Fonctions appelees par le trigger (droits de celui qui insere) et par audit:verify
GRANT EXECUTE ON FUNCTION audit.row_hash(audit.audit_logs), audit.chain_insert(),
    audit.forbid_change(), audit.verify_chain() TO backend;
