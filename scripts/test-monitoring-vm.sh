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
# 7. Qdrant (vm-data) exige une cle ;
# 8. portier HTTPS : un seul sur vm-app (projet partage, reseaux edge des deux environnements),
#    aucun ailleurs ; sur un seul serveur, seuls le portier (80, 443) et Grafana publient un port.
# =============================================================================
set -eu
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

# Valeurs factices pour les variables obligatoires, jamais le vrai .env
for v in BACKEND_APP_KEY BACKEND_DB_PASSWORD AGENTS_DB_PASSWORD POSTGRES_PASSWORD GRAFANA_ADMIN_PASSWORD \
    AGENT_EXTRACTION_SECRET AGENT_ANALYSIS_SECRET AGENT_NOTIFICATION_SECRET ORCHESTRATOR_SECRET \
    PROMETHEUS_CLIENT_SECRET KEYCLOAK_ADMIN_PASSWORD KEYCLOAK_DB_PASSWORD MONITORING_DB_PASSWORD QDRANT_API_KEY; do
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
        n && /^       / { next }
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
    [ "$vm" = app ] && set -- -f infra/edge/compose/vm-app.yml "$@"
    INTELLIOPS_ENV=$e docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
        -f "docker-compose.vm-$vm.yml" -f "monitoring/compose/vm-$vm.yml" "$@"
}
# ports_publies <config> : "service:port" publies, par ordre alphabetique
ports_publies() {
    echo "$1" | awk '/^  [a-z0-9-]+:$/ { s = $1; sub(/:$/, "", s) }
        /^        published: / { p = $2; gsub(/"/, "", p); print s ":" p }' | sort | paste -sd' ' -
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
    if [ "$2" = data ]; then
        echo "$config" | grep -q '^      QDRANT__SERVICE__API_KEY: factice$' || echec "vm-data ($1) : Qdrant n'exige pas de cle"
    fi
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

echo "== Portier HTTPS sur plusieurs VM"
for vm in app data llm monitoring; do
    for e in prod staging; do
        [ "$e" = staging ] && { [ "$vm" = llm ] || [ "$vm" = monitoring ]; } && continue
        # vm-app : exclu meme avec le profil edge ; ailleurs : absent sans ce profil (Ansible ne l'active pas)
        p=; [ "$vm" = app ] && p=edge
        s=$(export COMPOSE_PROFILES=$p; assembler "$e" "$vm" --services) || echec "configuration invalide ($vm, $e)"
        echo "$s" | grep -qx traefik && echec "vm-$vm ($e) : portier HTTPS dans le projet de l'environnement"
    done
done
for e in prod staging; do
    c=$(assembler "$e" app)
    echo "$c" | grep -qx '^  traefik:' && echec "vm-app ($e) : portier HTTPS dans le projet de l'environnement"
    echo "$c" | awk '/^networks:/ { t = 1 } t && /^  edge:/ { x = 1 } x && /^    external: true$/ { ok = 1 } END { exit !ok }' \
        || echec "vm-app ($e) : reseau edge non externe (cree par le projet partage)"
    echo "$c" | grep -q "^    name: intelliops-edge-$e\$" || echec "vm-app ($e) : reseau edge mal nomme"
    reseaux_verifier "$c" "vm-app ($e)" frontend "edge frontend-net"
done
partage=$(INTELLIOPS_ENV=prod docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
    -f docker-compose.vm-app.yml -f infra/edge/compose/partage.yml config) || echec "projet partage de vm-app invalide"
s=$(INTELLIOPS_ENV=prod docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
    -f docker-compose.vm-app.yml -f infra/edge/compose/partage.yml config --services | paste -sd' ' -)
[ "$s" = traefik ] || echec "projet partage de vm-app : services \"$s\", attendu \"traefik\""
reseaux_verifier "$partage" "vm-app (partage)" traefik "edge-prod edge-staging"
echo "$partage" | grep -qx '    name: intelliops-edge-staging' || echec "projet partage : reseau edge de staging absent"
echo "$partage" | grep -qx '    cgroup_parent: intelliops-prod.slice' || echec "projet partage : portier non range dans le dossier prod"
echo "  ok    portier seulement dans le projet partage de vm-app ; prod et staging sur leur reseau edge"

echo "== Webhooks sur plusieurs VM"
for e in prod staging; do
    # Fermes par defaut, meme sur vm-app
    assembler "$e" app --services | grep -qx webhook-gateway && echec "vm-app ($e) : webhooks ouverts sans le profil"
    c=$(COMPOSE_PROFILES=webhooks assembler "$e" app) || echec "configuration invalide (app, $e, webhooks)"
    reseaux_verifier "$c" "vm-app ($e)" webhook-gateway "edge webhooks-net"
    echo "$c" | grep -qx "          - webhooks-$e" || echec "vm-app ($e) : l'entree des webhooks ne s'appelle pas webhooks-$e"
    for vm in data llm monitoring; do
        [ "$e" = staging ] && [ "$vm" != data ] && continue
        s=$(COMPOSE_PROFILES=webhooks assembler "$e" "$vm" --services) || echec "configuration invalide ($vm, $e, webhooks)"
        echo "$s" | grep -qx webhook-gateway && echec "vm-$vm ($e) : entree des webhooks hors de vm-app"
    done
done
echo "  ok    fermes par defaut ; avec le profil, sur vm-app seulement, un nom par environnement"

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
unique_edge=$(INTELLIOPS_ENV='' docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
    --profile edge --profile webhooks config) || echec "configuration de production (portier) invalide"
p=$(ports_publies "$unique_edge")
[ "$p" = "grafana:3000 traefik:443 traefik:80" ] || echec "ports publies \"$p\", attendu \"grafana:3000 traefik:443 traefik:80\""
echo "$unique_edge" | awk '/^  grafana:$/ { g = 1 } g && /host_ip: 127.0.0.1/ { ok = 1 } END { exit !ok }' \
    || echec "Grafana publie ailleurs que sur 127.0.0.1"
reseaux_verifier "$unique_edge" "un seul serveur" traefik "edge"
reseaux_verifier "$unique_edge" "un seul serveur" webhook-gateway "edge webhooks-net"
echo "  ok    ni dossier d'environnement, ni collecteur, ni reception ; monitoring-net ferme"
echo "  ok    ports publies : $p (Grafana sur 127.0.0.1)"

echo "== Emails"
# Prod : sans serveur email, refus de demarrer (sinon invitations et mots de passe oublies perdus)
if SMTP_HOST='' docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
    config --quiet 2>/dev/null; then
    echec "production acceptee sans SMTP_HOST"
fi
prod_mail=$(SMTP_HOST=smtp.vrai.example assembler prod app)
n=$(echo "$prod_mail" | grep -c '^      MAIL_REQUIRE_TLS: "true"$' || true)
[ "$n" -ge 4 ] || echec "prod : chiffrement des emails exige par $n services du backend, attendu 4 ou plus"
echo "$prod_mail" | grep -q '^      MAIL_REQUIRE_TLS: "false"$' && echec "prod : un service du backend envoie sans chiffrement"
# Staging : meme si le .env donne le vrai serveur, aucun service ne le recoit
st_mail=$(SMTP_HOST=smtp.vrai.example SMTP_PASSWORD=mdp-du-vrai-serveur assembler staging app)
fuite=$(echo "$st_mail" | awk '/^services:/ { x = 1; next } /^[a-z]/ { x = 0 }
    x && /^  [a-z0-9-]+:$/ { s = $1 } x && /smtp\.vrai\.example|mdp-du-vrai-serveur/ { print s }' | sort -u | paste -sd' ' -)
[ -z "$fuite" ] || echec "staging : vrai serveur email transmis a $fuite"
mp=$(echo "$st_mail" | awk '/^  mailpit:$/ { x = 1; print; next } x && /^  [^ ]/ { x = 0 } x')
[ -n "$mp" ] || echec "staging : boite de test (mailpit) absente"
echo "$mp" | grep -qx '        host_ip: 127.0.0.1' || echec "staging : mailpit publie ailleurs que sur 127.0.0.1"
echo "$mp" | grep -qx '    read_only: true' || echec "staging : mailpit pas en lecture seule"
echo "$mp" | grep -qx '    user: 65534:65534' || echec "staging : mailpit pas sous nobody"
echo "$mp" | grep -qx '      MP_UI_AUTH_FILE: /run/secrets/mailpit/htpasswd' || echec "staging : mailpit sans mot de passe"
echo "$mp" | grep -q 'MP_SMTP_RELAY' && echec "staging : mailpit relaie les emails vers l'exterieur"
reseaux_verifier "$st_mail" "staging" mailpit "backend-net"
echo "$prod_mail" | grep -qx '  mailpit:' && echec "prod : boite de test presente"
# Liens des emails (invitation, mot de passe oublie) : adresse publique, jamais localhost
if BACKEND_APP_URL='' docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
    config --quiet 2>/dev/null; then
    echec "production acceptee sans BACKEND_APP_URL (liens des emails vers localhost)"
fi
liens=$(BACKEND_APP_URL=https://app.exemple.test assembler prod app | grep -c '^      FRONTEND_URL: https://app.exemple.test$' || true)
[ "$liens" -ge 4 ] || echec "prod : liens des emails hors de l'adresse publique ($liens services sur 4)"
echo "  ok    prod : serveur email obligatoire, chiffrement exige, liens vers l'adresse publique"
echo "  ok    staging : tout va dans la boite de test (127.0.0.1, mot de passe, sans relais), meme avec le vrai serveur dans le .env"

echo "== Nom de l'environnement et journaux"
# Staging = vraie configuration de prod : APP_ENV du .env ignore (prod ou staging : INTELLIOPS_ENV)
for e in prod staging; do
    c=$(APP_ENV=staging LOG_LEVEL=DEBUG assembler "$e" app)
    autres=$(echo "$c" | awk '/^services:/ { x = 1; next } /^[a-z]/ { x = 0 }
        x && /^  [a-z0-9-]+:$/ { s = $1 } x && /^      APP_ENV: / && $2 != "production" { print s }' | sort -u | paste -sd' ' -)
    [ -z "$autres" ] || echec "$e : APP_ENV autre que production pour $autres"
    for s in backend agents-api; do
        n=$(echo "$c" | awk -v s="  $s:" '$0 == s { x = 1; next } x && /^  [^ ]/ { x = 0 } x && /^      LOG_LEVEL: DEBUG$/ { print }' | wc -l)
        [ "$n" -eq 1 ] || echec "$e : $s ne recoit pas LOG_LEVEL du .env"
    done
done
# Une seule variable pour PHP et Python : en majuscules (Python refuse "info")
grep -qx 'LOG_LEVEL=INFO' .env.example || echec ".env.example : LOG_LEVEL doit valoir INFO (majuscules)"
echo "  ok    APP_ENV=production en prod et en staging, LOG_LEVEL du .env transmis au backend et aux agents"

echo "== Donnees du staging"
# Base et application du staging attendent le controle "verif-staging" (nom de base, dossier)
for vm in app data; do
    c=$(assembler staging "$vm")
    attendus=postgres; [ "$vm" = app ] && attendus="agents-api agents-worker backend-migrate"
    for s in $attendus; do
        echo "$c" | awk -v s="  $s:" '$0 == s { x = 1; next } x && /^  [^ ]/ { x = 0 }
            x && /^      verif-staging:$/ { d = 1 } x && d && /condition: service_completed_successfully/ { ok = 1 }
            END { exit !ok }' || echec "vm-$vm (staging) : $s demarre sans attendre verif-staging"
    done
    echo "$c" | awk '/^  verif-staging:$/ { x = 1; next } x && /^  [^ ]/ { x = 0 } x && /^    network_mode: none$/ { ok = 1 } END { exit !ok }' \
        || echec "vm-$vm (staging) : verif-staging relie a un reseau"
done
assembler prod app --services | grep -qx verif-staging && echec "prod : verif-staging present"
echo "  ok    base et application du staging attendent verif-staging (sans reseau) ; absent en prod"

echo "== Sauvegardes de PostgreSQL"
# Production : envoi continu des journaux + postgres-sauvegarde sur vm-data seulement, donnees
# de la base en lecture seule pour lui. Staging : ni envoi, ni sauvegarde, ni secrets.
bloc_service() { awk -v s="  $1:" '$0 == s { x = 1; print; next } x && /^  [^ ]/ { x = 0 } x'; }
c=$(assembler prod data)
echo "$c" | bloc_service postgres | grep -q 'archive_command=pgbackrest archive-push %p' \
    || echec "vm-data (prod) : postgres n'envoie pas ses journaux de modifications"
echo "$c" | bloc_service postgres | grep -Eq 'image: (.*/)?intelliops/postgres:' \
    || echec "vm-data (prod) : postgres sans l'image d'IntelliOps (pgBackRest absent)"
echo "$c" | bloc_service postgres-sauvegarde | awk '/target: \/var\/lib\/postgresql\/data$/ { t = 1; next }
    t && /read_only: true/ { ok = 1 } t && /^      - / { t = 0 } END { exit !ok }' \
    || echec "vm-data (prod) : donnees de la base modifiables par postgres-sauvegarde"
echo "$c" | bloc_service postgres-sauvegarde | grep -q 'PGBACKREST_REPO1_CIPHER_TYPE: aes-256-cbc' \
    || echec "vm-data (prod) : sauvegardes non chiffrees"
for vm in app llm monitoring; do
    assembler prod "$vm" --services | grep -qx postgres-sauvegarde && echec "vm-$vm (prod) : postgres-sauvegarde present"
done
c=$(assembler staging data)
echo "$c" | grep -q 'archive_mode=on' && echec "vm-data (staging) : journaux du staging envoyes au stockage"
echo "$c" | grep -q 'target: /run/secrets/sauvegarde' && echec "vm-data (staging) : secrets des sauvegardes donnes au staging"
assembler staging data --services | grep -qx postgres-sauvegarde && echec "vm-data (staging) : postgres-sauvegarde present"
echo "  ok    prod : envoi continu, postgres-sauvegarde sur vm-data seulement, chiffre, base en lecture seule"
echo "  ok    staging : ni envoi, ni sauvegarde, ni secrets"

echo "== Images d'IntelliOps"
for registre in "" registry.example.com/groupe/intelliops; do
    images=$(IMAGE_REGISTRY=$registre IMAGE_TAG=v9 assembler staging app | sed -n 's/^    image: //p' \
        | grep -E '/(backend|agents|frontend):' | sort -u | paste -sd' ' -)
    attendu="${registre:-intelliops}/agents:v9 ${registre:-intelliops}/backend:v9 ${registre:-intelliops}/frontend:v9"
    [ "$images" = "$attendu" ] || echec "images \"$images\", attendu \"$attendu\""
    echo "  ok    IMAGE_REGISTRY=${registre:-(vide)} : $images"
done
