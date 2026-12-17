#!/bin/sh
# =============================================================================
# Monitoring sur plusieurs VM : configuration Compose de chaque VM, production et staging.
#
#   sh scripts/test-monitoring-vm.sh      (aussi lance par "make test-monitoring" et par la CI)
#
# Assemble les memes fichiers que le deploiement, sans rien demarrer, et verifie :
# 1. les services de monitoring presents sur chaque VM, et eux seuls ;
# 2. chaque conteneur est range dans le dossier de son environnement (cgroup_parent). Un oubli
#    le rendrait invisible : ni "prod" ni "staging" dans les alertes ;
# 3. chaque collecteur lit sa configuration et SON mot de passe (staging : jamais celui de prod) ;
# 4. un seul serveur (INTELLIOPS_ENV vide) : rien ne change.
# =============================================================================
set -eu
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

# Valeurs factices pour les variables obligatoires, jamais le vrai .env
for v in BACKEND_APP_KEY BACKEND_DB_PASSWORD AGENTS_DB_PASSWORD POSTGRES_PASSWORD GRAFANA_ADMIN_PASSWORD \
    AGENT_EXTRACTION_SECRET AGENT_ANALYSIS_SECRET AGENT_NOTIFICATION_SECRET ORCHESTRATOR_SECRET \
    PROMETHEUS_CLIENT_SECRET KEYCLOAK_ADMIN_PASSWORD KEYCLOAK_DB_PASSWORD MONITORING_DB_PASSWORD; do
    export "$v=factice"
done
export BIND_IP=10.0.0.10 MONITORING_IP=10.0.0.14
unset COMPOSE_PROFILES COMPOSE_FILE COMPOSE_PROJECT_NAME

echec() { echo "ECHEC : $*" >&2; exit 1; }
# assembler <env> <vm> [arguments de "config"]
assembler() {
    e=$1; vm=$2; shift 2
    set -- config "$@"
    [ "$e" = staging ] && set -- -f monitoring/compose/staging.yml "$@"
    INTELLIOPS_ENV=$e docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
        -f "docker-compose.vm-$vm.yml" -f "monitoring/compose/vm-$vm.yml" "$@"
}

# verifier <env> <vm> <services de monitoring attendus, par ordre alphabetique>
verifier() {
    services=$(assembler "$1" "$2" --services) || echec "configuration invalide ($2, $1)"
    trouves=$(echo "$services" | grep -xE 'alertmanager|cadvisor|collecteur|grafana|node-exporter|postgres-exporter|prometheus|reception' | sort | paste -sd' ' -)
    [ "$trouves" = "$3" ] || echec "vm-$2 ($1) : services de monitoring \"$trouves\", attendu \"$3\""
    config=$(assembler "$1" "$2")
    ranges=$(echo "$config" | grep -cx "    cgroup_parent: intelliops-$1.slice" || true)
    total=$(echo "$services" | wc -l)
    [ "$ranges" -eq "$total" ] || echec "vm-$2 ($1) : $ranges conteneurs ranges sur $total (cgroup_parent manquant dans docker-compose.prod.yml)"
    if [ "$2" != monitoring ]; then
        echo "$config" | grep -q "source: .*collecteurs[/\\\\]$1[/\\\\]$2\.yml\$" || echec "vm-$2 ($1) : mauvaise configuration du collecteur"
        echo "$config" | grep -q "file: .*password-$1\$" || echec "vm-$2 ($1) : mauvais mot de passe du collecteur"
    fi
    echo "  ok    vm-$2 ($1) : $trouves ; $total conteneurs ranges"
}

echo "== Compose de chaque VM"
verifier prod app "cadvisor collecteur node-exporter"
verifier prod data "cadvisor collecteur node-exporter postgres-exporter"
verifier prod llm "cadvisor collecteur node-exporter"
verifier prod monitoring "alertmanager cadvisor grafana node-exporter prometheus reception"
verifier staging app "collecteur"
verifier staging data "collecteur postgres-exporter"

echo "== Un seul serveur"
unique=$(INTELLIOPS_ENV='' docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml config) \
    || echec "configuration de production invalide"
if echo "$unique" | grep "cgroup_parent:" | grep -vq 'cgroup_parent: ""$'; then echec "cgroup_parent present sur un seul serveur"; fi
if echo "$unique" | grep -qE "^  (collecteur|reception):"; then echec "collecteur ou reception actifs sur un seul serveur"; fi
echo "  ok    ni dossier d'environnement, ni collecteur, ni reception"
