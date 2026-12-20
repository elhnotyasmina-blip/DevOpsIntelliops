#!/bin/sh
# =============================================================================
# Portier HTTPS (Traefik) : vrai test, avec la configuration de production.
#
#   sh scripts/test-edge.sh      (aussi lance par "make test-edge" et par la CI)
#
# Demarre un projet jetable (intelliops-test-edge) : Traefik et le nginx du frontend tels
# qu'en production, certificats de notre autorite de test, backend remplace par un echo.
# Verifie depuis un conteneur client (aucun port publie sur la machine) :
#   HTTP redirige vers HTTPS, HSTS, TLS 1.2 et 1.3 acceptes, nom inconnu refuse, vraie adresse
#   du client transmise au backend (meme si le client en invente une), "https" transmis,
#   staging refuse hors des adresses autorisees, webhooks seulement sur /ingest/, ceux du staging
#   jamais melanges avec ceux de la production et fermes par defaut,
#   demarrage refuse si la configuration est incomplete, conteneur durci.
# Fichiers COPIES dans des volumes jetables (docker cp), jamais montes depuis le poste : marche
# aussi avec un Docker distant (CI). Certificats crees dans un conteneur (openssl d'Alpine).
# Supprime tout a la fin, meme en cas d'echec.
# =============================================================================
set -eu
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

projet=intelliops-test-edge
curl_image=curlimages/curl:8.17.0@sha256:935d9100e9ba842cdb060de42472c7ca90cfe9a7c96e4dacb55e79e560b3ff40
alpine_image=alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f
volumes="config secrets frontend echo"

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

dc() {
    docker compose -p "$projet" --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
        -f scripts/test-edge/compose.yml --profile edge "$@"
}
nettoyer() {
    dc down -v --remove-orphans >/dev/null 2>&1 || true
    docker rm -f "$projet-copie" >/dev/null 2>&1 || true
    for v in $volumes; do docker volume rm "$projet-$v" >/dev/null 2>&1 || true; done
}
trap nettoyer EXIT
echec() { echo "ECHEC : $*" >&2; exit 1; }
ok() { echo "  ok    $*"; }

# copier <volume> <source> <cible dans le volume> [commande a lancer ensuite dans /v]
copier() {
    docker volume create "$projet-$1" >/dev/null
    docker container create --name "$projet-copie" -v "$projet-$1:/v" "$alpine_image" sh -c "${4:-true}" >/dev/null
    docker cp "$2" "$projet-copie:$3" >/dev/null
    docker start -a "$projet-copie" >/dev/null || { docker rm -f "$projet-copie" >/dev/null; return 1; }
    docker rm "$projet-copie" >/dev/null
}

echo "== Fichiers et certificats de test (notre autorite)"
copier config infra/edge/. /v/
copier frontend frontend/docker/nginx.conf /v/default.conf
copier echo scripts/test-edge/echo.conf /v/default.conf
copier secrets scripts/edge-certificat.sh /tmp/edge-certificat.sh \
    "apk add --no-cache -q openssl >/dev/null && sh /tmp/edge-certificat.sh /v prod app.test hooks.test >/dev/null \
     && sh /tmp/edge-certificat.sh /v staging staging.test hooks-staging.test >/dev/null \
     && chmod 755 /v /v/autorite && chmod 644 /v/*.crt /v/autorite/autorite.crt" || echec "creation des certificats de test"
ok "configuration copiee ; certificats prod (app.test, hooks.test) et staging (staging.test, hooks-staging.test)"

echo "== Configuration incomplete : demarrage refuse"
for cas in "EDGE_APP_DOMAINE=" "EDGE_CERTIFICATS=acme" "EDGE_APP_DOMAINE=App.Test;" "EDGE_CERTIFICATS=autre" \
    "EDGE_HOOKS_STAGING_DOMAINE=hooks.test" "EDGE_HOOKS_STAGING_DOMAINE=app.test"; do
    sortie=$(env "$cas" docker compose -p "$projet" --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml \
        -f scripts/test-edge/compose.yml --profile edge run --rm --no-deps -T traefik </dev/null 2>&1) \
        && echec "demarrage accepte avec $cas"
    echo "$sortie" | grep -q "portier HTTPS :" || echec "$cas : message attendu absent ($sortie)"
    ok "$cas : refuse ($(echo "$sortie" | grep -m1 'portier HTTPS :' | cut -c1-90))"
done

echo "== Demarrage"
dc up -d --no-deps traefik frontend backend echo-staging </dev/null >/dev/null 2>&1 || { dc logs --tail 30; echec "demarrage"; }
# Docker verifie toutes les 30 s : 3 minutes, pour une machine lente (premiere verification ratee)
for _ in $(seq 90); do
    etat=$(docker inspect -f '{{.State.Health.Status}}' "$projet-traefik-1" 2>/dev/null || echo absent)
    [ "$etat" = healthy ] && break
    sleep 2
done
[ "$etat" = healthy ] || { dc logs --tail 30 traefik; echec "Traefik pas pret ($etat)"; }
ok "Traefik pret"

# client <commandes> : conteneur sur le reseau edge, l'autorite de test installee (certificat
# public seulement : les cles restent lisibles par root seul). Un echec de curl n'arrete pas le
# script : c'est la verification qui suit qui l'explique.
client() {
    docker run --rm --network intelliops-test-edge -v "$projet-secrets:/s:ro" \
        --entrypoint sh "$curl_image" -c "$1" </dev/null || true
}
https='curl -s --max-time 10 --cacert /s/autorite/autorite.crt'

echo "== Verifications"
r=$(client "curl -s -o /dev/null -w '%{http_code} %{redirect_url}' --max-time 10 --connect-to app.test:80:traefik:8080 http://app.test/page")
# Redirection permanente (301 ou 308), vers la meme page en HTTPS
echo "$r" | grep -qxE '30[18] https://app\.test(:443)?/page' || echec "redirection HTTP : $r"
ok "HTTP redirige vers HTTPS ($r)"

r=$(client "$https -D - -o /dev/null --connect-to app.test:443:traefik:8443 https://app.test/")
echo "$r" | head -n 1 | grep -q ' 200' || echec "HTTPS app.test : $(echo "$r" | head -n 1)"
echo "$r" | grep -qi '^strict-transport-security: max-age=31536000' || echec "HSTS absent"
if echo "$r" | grep -qi '^server:'; then echec "en-tete Server present"; fi
ok "HTTPS app.test : 200, HSTS 1 an, pas d'en-tete Server"

for v in 1.2 1.3; do
    r=$(client "$https -o /dev/null -w '%{http_code}' --tlsv$v --tls-max $v --connect-to app.test:443:traefik:8443 https://app.test/")
    [ "$r" = 200 ] || echec "TLS $v : $r"
done
ok "TLS 1.2 et 1.3 acceptes (TLS 1.0 et 1.1 : minVersion VersionTLS12 dans routes.yml)"

r=$(client "$https -o /dev/null --connect-to inconnu.test:443:traefik:8443 https://inconnu.test/; echo \$?")
[ "$r" != 0 ] || echec "nom inconnu accepte"
ok "nom inconnu : connexion TLS refusee (code curl $r)"

r=$(client "echo moi=\$(hostname -i); $https -H 'X-Forwarded-For: 1.2.3.4' -H 'X-Forwarded-Proto: http' --connect-to app.test:443:traefik:8443 https://app.test/api/echo")
moi=$(echo "$r" | sed -n 's/^moi=\([0-9.]*\).*/\1/p')
echo "$r" | grep -q "^xff=$moi proto=https host=app.test" || echec "adresse ou protocole transmis au backend : $r"
ok "backend : vraie adresse du client ($moi, pas 1.2.3.4 inventee) et proto=https"

r=$(client "$https -o /dev/null -w '%{http_code}' --connect-to staging.test:443:traefik:8443 https://staging.test/")
[ "$r" = 403 ] || echec "staging hors liste : $r"
ok "staging depuis une adresse non autorisee : 403"

r=$(client "$https -w ' %{http_code}' --connect-to hooks.test:443:traefik:8443 https://hooks.test/ingest/gitlab; $https -o /dev/null -w ' %{http_code}' --connect-to hooks.test:443:traefik:8443 https://hooks.test/api/echo")
echo "$r" | grep -q 'uri=/ingest/gitlab' || echec "webhooks /ingest/ : $r"
echo "$r" | grep -q ' 404$' || echec "webhooks hors /ingest/ : $r"
echo "$r" | grep -q 'serveur=echo-staging' && echec "webhooks de production envoyes au staging : $r"
ok "webhooks : /ingest/ transmis, le reste 404"

hs='--connect-to hooks-staging.test:443:traefik:8443 https://hooks-staging.test'
r=$(client "$https $hs/ingest/gitlab; $https -o /dev/null -w ' %{http_code}' $hs/api/echo")
echo "$r" | grep -q 'uri=/ingest/gitlab serveur=echo-staging' || echec "webhooks du staging : $r"
echo "$r" | grep -q ' 404$' || echec "webhooks du staging hors /ingest/ : $r"
ok "webhooks du staging : recus par le staging, pas par la production ; le reste 404"

d=$(docker inspect -f '{{.HostConfig.ReadonlyRootfs}} {{.HostConfig.CapDrop}} {{.HostConfig.SecurityOpt}}' "$projet-traefik-1")
[ "$d" = "true [ALL] [no-new-privileges:true]" ] || echec "durcissement de Traefik : $d"
if docker inspect -f '{{range .Mounts}}{{.Source}} {{end}}' "$projet-traefik-1" | grep -q 'docker.sock'; then echec "socket Docker monte"; fi
ok "Traefik durci : lecture seule, aucune permission, no-new-privileges, pas de socket Docker"

echo "== Staging autorise"
EDGE_STAGING_IP_AUTORISEES="10.0.0.0/8, 172.16.0.0/12,192.168.0.0/16" dc up -d --no-deps traefik </dev/null >/dev/null 2>&1
for _ in $(seq 30); do
    r=$(client "$https -o /dev/null -w '%{http_code}' --connect-to staging.test:443:traefik:8443 https://staging.test/" || true)
    [ "$r" = 200 ] && break
    sleep 2
done
[ "$r" = 200 ] || echec "staging depuis une adresse autorisee : $r"
ok "staging depuis une adresse autorisee : 200"

echo "== Webhooks du staging fermes par defaut"
EDGE_HOOKS_STAGING_DOMAINE="" dc up -d --no-deps traefik </dev/null >/dev/null 2>&1
# D'abord la production : prouve que le portier est pret (sinon un refus ne prouverait rien)
for _ in $(seq 30); do
    r=$(client "$https -o /dev/null -w '%{http_code}' --connect-to hooks.test:443:traefik:8443 https://hooks.test/ingest/gitlab")
    [ "$r" = 200 ] && break
    sleep 2
done
[ "$r" = 200 ] || echec "webhooks de production apres fermeture de ceux du staging : $r"
r=$(client "$https -o /dev/null -w '%{http_code}' $hs/ingest/gitlab")
[ "$r" = 404 ] || echec "webhooks du staging ouverts sans EDGE_HOOKS_STAGING_DOMAINE : $r"
ok "EDGE_HOOKS_STAGING_DOMAINE vide : 404, production toujours ouverte"

echo
echo "Tous les tests du portier HTTPS passent"
