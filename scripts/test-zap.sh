#!/bin/sh
# =============================================================================
# DAST : OWASP ZAP (baseline) regarde IntelliOps comme un visiteur, sans l'attaquer.
#
#   sh scripts/test-zap.sh [image_du_frontend]   (aussi lance par "make test-zap" et par la CI)
#       Demarre un projet jetable (intelliops-test-zap) : vrai portier HTTPS et vrai frontend
#       (image de production, construite ici si aucune n'est donnee), backend remplace par un echo.
#   ZAP_URL=https://... sh scripts/test-zap.sh
#       Scanne un site deja deploye (staging, production) : rien n'est demarre.
#
# Regles : infra/zap/regles.conf (FAIL bloque, WARN signale, IGNORE). Rapports : reports/zap/.
# Codes de ZAP : 0 rien, 2 avertissements (passe), 1 regle FAIL (echec), autre = ZAP en panne.
# Canari : echec si ZAP n'a applique aucune regle (rien visite = pas de faux vert).
# Fichiers COPIES dans des volumes (docker cp), jamais montes : marche avec un Docker distant (CI).
# Supprime tout a la fin, meme en cas d'echec.
# =============================================================================
set -eu
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

zap_image=ghcr.io/zaproxy/zaproxy:2.17.1@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c
alpine_image=alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f
projet=intelliops-test-zap
rapports=reports/zap
volumes="config secrets frontend echo zap"
url=${ZAP_URL:-}

dc() {
    docker compose -p "$projet" --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
        -f scripts/test-edge/compose.yml -f scripts/test-zap/compose.yml --profile edge "$@"
}
nettoyer() {
    [ -n "$url" ] || dc down -v --remove-orphans >/dev/null 2>&1 || true
    docker rm -f "$projet-copie" "$projet-zap" >/dev/null 2>&1 || true
    for v in $volumes; do docker volume rm "$projet-$v" >/dev/null 2>&1 || true; done
}
trap nettoyer EXIT
echec() { echo "ECHEC : $*" >&2; exit 1; }

# copier <volume> <source> <cible dans le volume> [commande a lancer ensuite dans /v]
copier() {
    docker volume create "$projet-$1" >/dev/null
    docker container create --name "$projet-copie" -v "$projet-$1:/v" "$alpine_image" sh -c "${4:-true}" >/dev/null
    docker cp "$2" "$projet-copie:$3" >/dev/null
    docker start -a "$projet-copie" >/dev/null || { docker rm -f "$projet-copie" >/dev/null; return 1; }
    docker rm "$projet-copie" >/dev/null
}

if [ -n "$url" ]; then
    case "$url" in https://*) ;; *) echec "ZAP_URL doit commencer par https:// ($url)" ;; esac
    reseau=""
    cible=$url
    echo "== Site deja deploye : $cible"
else
    # Valeurs factices pour les variables obligatoires, jamais le vrai .env
    for v in BACKEND_APP_KEY BACKEND_DB_PASSWORD AGENTS_DB_PASSWORD POSTGRES_PASSWORD GRAFANA_ADMIN_PASSWORD \
        AGENT_EXTRACTION_SECRET AGENT_ANALYSIS_SECRET AGENT_NOTIFICATION_SECRET ORCHESTRATOR_SECRET \
        PROMETHEUS_CLIENT_SECRET KEYCLOAK_ADMIN_PASSWORD KEYCLOAK_DB_PASSWORD MONITORING_DB_PASSWORD QDRANT_API_KEY; do
        export "$v=factice"
    done
    unset COMPOSE_PROFILES COMPOSE_FILE COMPOSE_PROJECT_NAME INTELLIOPS_ENV
    export EDGE_CERTIFICATS=fichiers EDGE_APP_DOMAINE=app.test EDGE_STAGING_DOMAINE=staging.test \
        EDGE_HOOKS_DOMAINE=hooks.test EDGE_HOOKS_STAGING_DOMAINE=hooks-staging.test \
        EDGE_STAGING_IP_AUTORISEES=203.0.113.7 EDGE_HTTPS_PORT=443

    ZAP_FRONTEND_IMAGE=${1:-}
    if [ -z "$ZAP_FRONTEND_IMAGE" ]; then
        echo "== Image de production du frontend"
        ZAP_FRONTEND_IMAGE=intelliops/frontend:test-zap
        docker build -q --target production -t "$ZAP_FRONTEND_IMAGE" frontend >/dev/null || echec "construction du frontend"
    fi
    export ZAP_FRONTEND_IMAGE

    echo "== Portier HTTPS et vrai frontend ($ZAP_FRONTEND_IMAGE)"
    copier config infra/edge/. /v/
    copier echo scripts/test-edge/echo.conf /v/default.conf
    docker volume create "$projet-frontend" >/dev/null
    copier secrets scripts/edge-certificat.sh /tmp/edge-certificat.sh \
        "apk add --no-cache -q openssl >/dev/null && sh /tmp/edge-certificat.sh /v prod app.test hooks.test >/dev/null \
         && sh /tmp/edge-certificat.sh /v staging staging.test hooks-staging.test >/dev/null \
         && chmod 755 /v /v/autorite && chmod 644 /v/*.crt /v/autorite/autorite.crt" || echec "certificats de test"
    dc up -d --no-deps traefik frontend backend echo-staging </dev/null >/dev/null 2>&1 || { dc logs --tail 30; echec "demarrage"; }
    # Docker verifie toutes les 30 s : 3 minutes, pour une machine lente
    for _ in $(seq 90); do
        t=$(docker inspect -f '{{.State.Health.Status}}' "$projet-traefik-1" 2>/dev/null || echo absent)
        f=$(docker inspect -f '{{.State.Health.Status}}' "$projet-frontend-1" 2>/dev/null || echo absent)
        [ "$t" = healthy ] && [ "$f" = healthy ] && break
        sleep 2
    done
    [ "$t" = healthy ] && [ "$f" = healthy ] || { dc logs --tail 30 traefik frontend; echec "pas pret (traefik $t, frontend $f)"; }
    ip=$(docker inspect -f '{{with index .NetworkSettings.Networks "intelliops-test-zap"}}{{.IPAddress}}{{end}}' "$projet-traefik-1")
    [ -n "$ip" ] || echec "adresse du portier introuvable"
    # Port interne du portier (8443) : ZAP est sur le reseau prive, aucun port publie sur la machine
    reseau="--network intelliops-test-zap --add-host app.test:$ip"
    cible=https://app.test:8443/
fi

echo "== ZAP baseline : $cible"
copier zap infra/zap/regles.conf /v/regles.conf "chmod 777 /v && chmod 644 /v/regles.conf"
code=0
# shellcheck disable=SC2086
docker run --name "$projet-zap" $reseau --memory 1g --cpus 1 -v "$projet-zap:/zap/wrk:rw" "$zap_image" \
    zap-baseline.py -t "$cible" -c regles.conf -m 3 -J zap.json -r zap.html -w zap.md </dev/null \
    >"$projet-sortie.txt" 2>&1 || code=$?
rm -rf "$rapports"
mkdir -p "$rapports"
mv "$projet-sortie.txt" "$rapports/sortie.txt"
docker container create --name "$projet-copie" -v "$projet-zap:/v" "$alpine_image" true >/dev/null
docker cp "$projet-copie:/v/." "$rapports/" >/dev/null || true
docker rm "$projet-copie" >/dev/null
grep -E '^(FAIL|WARN)-NEW|^FAIL-NEW: ' "$rapports/sortie.txt" || true
echo "Rapports : $rapports/ (zap.html, zap.json, zap.md, sortie.txt)"

passees=$(sed -n 's/.*PASS: \([0-9][0-9]*\).*/\1/p' "$rapports/sortie.txt" | tail -n 1)
[ "${passees:-0}" -gt 0 ] || { tail -n 20 "$rapports/sortie.txt" >&2; echec "canari : ZAP n'a applique aucune regle (rien visite ?)"; }

case "$code" in
    0) echo "ZAP : rien a signaler ($passees regles passees)" ;;
    2) echo "ZAP : avertissements seulement, voir le rapport ($passees regles passees)" ;;
    1) echec "ZAP : au moins une regle FAIL (infra/zap/regles.conf)" ;;
    *) tail -n 20 "$rapports/sortie.txt" >&2; echec "ZAP en panne (code $code)" ;;
esac
