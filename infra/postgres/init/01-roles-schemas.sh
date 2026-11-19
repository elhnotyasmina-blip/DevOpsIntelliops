#!/bin/sh
# =============================================================================
# Base PostgreSQL commune : un role + un schema par service.
#
#   base $POSTGRES_DB
#   |-- schema backend  <- role backend  (Laravel)
#   `-- schema agents   <- role agents   (FastAPI / LangGraph)
#
# Chaque role ne voit que son schema (search_path) et n'a aucun droit sur les autres.
# - Execute automatiquement par l'image postgres a la 1re initialisation du volume.
# - Idempotent : rejouable sur un volume existant avec `make db-init`.
# =============================================================================
set -e
: "${BACKEND_DB_PASSWORD:?BACKEND_DB_PASSWORD manquant}"
: "${AGENTS_DB_PASSWORD:?AGENTS_DB_PASSWORD manquant}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v backend_password="$BACKEND_DB_PASSWORD" \
     -v agents_password="$AGENTS_DB_PASSWORD" <<'SQL'
SELECT 'CREATE ROLE backend' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'backend')\gexec
SELECT 'CREATE ROLE agents'  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agents')\gexec
ALTER ROLE backend WITH LOGIN PASSWORD :'backend_password';
ALTER ROLE agents  WITH LOGIN PASSWORD :'agents_password';

CREATE SCHEMA IF NOT EXISTS backend AUTHORIZATION backend;
CREATE SCHEMA IF NOT EXISTS agents  AUTHORIZATION agents;
ALTER ROLE backend SET search_path = backend;
ALTER ROLE agents  SET search_path = agents;

-- Personne d'autre que l'administrateur n'utilise le schema public ni ne se connecte
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"DBNAME" TO backend, agents;
SQL
