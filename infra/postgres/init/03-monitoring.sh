#!/bin/sh
# =============================================================================
# Role "monitoring" pour postgres-exporter (Prometheus).
#
# - pg_monitor : lecture des statistiques de PostgreSQL (connexions, taille, transactions)
# - AUCUN droit sur les schemas backend, agents ni audit : il ne lit aucune donnee
# - Cree seulement si MONITORING_DB_PASSWORD est renseigne (sinon : rien a faire)
# - Execute automatiquement a la 1re initialisation du volume ; sur un volume existant :
#   make db-init. Idempotent.
# =============================================================================
set -e

if [ -z "$MONITORING_DB_PASSWORD" ]; then
    echo "MONITORING_DB_PASSWORD vide : role monitoring non cree"
    exit 0
fi

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v monitoring_password="$MONITORING_DB_PASSWORD" <<'SQL'
SELECT 'CREATE ROLE monitoring' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'monitoring')\gexec
ALTER ROLE monitoring WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'monitoring_password';
GRANT pg_monitor TO monitoring;
GRANT CONNECT ON DATABASE :"DBNAME" TO monitoring;
SQL
