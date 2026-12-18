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
# 4. un seul serveur (INTELLIOPS_ENV vide) : rien ne change ;
# 5. le reseau du monitoring est ferme (sans sortie) et chaque service n'a que ses reseaux ;
# 6. les images d'IntelliOps viennent du registre indique (IMAGE_REGISTRY), sinon des images locales.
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
# reseaux <config> <service> : ses reseaux, par ordre alphabetique
reseaux() {
    echo "$1" | awk -v s="  $2:" '$0 == s { x = 1; next }
        x && /^ ? ?[^ ]/ { x = 0 }
        x && /^    networks:/ { n = 1; next }
        n && /^      [^ ]/ { sub(/^ +/, ""); sub(/:.*/, ""); print; next }
        n { n = 0 }' | sort | paste -sd' ' -
}
# reseaux_verifier <config> <ou> <service> <reseaux attendus>
reseaux_verifier() {
    r=$(reseaux "$1" "$3")
    [ "$r" = "$4" ] || echec "$2 : $3 sur \"$r\", attendu \"$4\""
}
# ferme_verifier <config> <ou> : monitoring-net sans sortie
ferme_verifier() {
    echo "$1" | awk '/^networks:/ { t = 1; next } t && /^[^ ]/ { t = 0 }
        t && /^  monitoring-net:/ { m = 1; next } m && /^  [^ ]/ { m = 0 }
        m && /^    internal: true$/ { ok = 1 } END { exit !ok }' \
        || echec "$2 : monitoring-net n'est pas ferme (internal: true)"
}
# assembler <env> <vm> [arguments de "config"]
assembler() {
    e=$1; vm=$2; shift 2
    set -- config "$@"
    [ "$e" = staging ] && set -- -f docker-compose.staging.yml "$@"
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
    ferme_verifier "$config" "vm-$2 ($1)"
    for s in $trouves; do
        case $s in
            alertmanager) attendu="alertes-net monitoring-net" ;;
            grafana) attendu="grafana-net monitoring-net" ;;
            reception) attendu="monitoring-net reception-net" ;;
            collecteur) attendu="backend-net monitoring-net" ;;
            postgres-exporter) attendu="backend-net" ;;
            *) attendu="monitoring-net" ;;
        esac
        reseaux_verifier "$config" "vm-$2 ($1)" "$s" "$attendu"
    done
    echo "  ok    vm-$2 ($1) : $trouves ; $total conteneurs ranges ; reseaux"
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
ferme_verifier "$unique" "un seul serveur"
reseaux_verifier "$unique" "un seul serveur" prometheus "backend-net monitoring-net"
reseaux_verifier "$unique" "un seul serveur" alertmanager "alertes-net monitoring-net"
reseaux_verifier "$unique" "un seul serveur" grafana "grafana-net monitoring-net"
reseaux_verifier "$unique" "un seul serveur" cadvisor "monitoring-net"
echo "  ok    ni dossier d'environnement, ni collecteur, ni reception ; monitoring-net ferme"

echo "== Images d'IntelliOps"
for registre in "" registry.example.com/groupe/intelliops; do
    images=$(IMAGE_REGISTRY=$registre IMAGE_TAG=v9 assembler staging app | sed -n 's/^    image: //p' \
        | grep -E '/(backend|agents|frontend):' | sort -u | paste -sd' ' -)
    attendu="${registre:-intelliops}/agents:v9 ${registre:-intelliops}/backend:v9 ${registre:-intelliops}/frontend:v9"
    [ "$images" = "$attendu" ] || echec "images \"$images\", attendu \"$attendu\""
    echo "  ok    IMAGE_REGISTRY=${registre:-(vide)} : $images"
done
