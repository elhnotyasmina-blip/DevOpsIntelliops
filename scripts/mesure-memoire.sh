#!/bin/sh
# Memoire reelle de chaque service de production : base des limites de docker-compose.prod.yml
# et des dossiers prod/staging de chaque VM (docs/architecture/memoire.md).
#
# Projet jetable (efface a la fin) : images de production, configuration de production, un seul
# serveur. Pas de LLM (Ollama sur sa VM) ni de stockage des sauvegardes. Mesures :
#   - au repos, 2 minutes apres le demarrage ;
#   - maximum atteint depuis le demarrage (memory.peak du noyau), apres un peu de trafic.
# A refaire quand un service change beaucoup (RAG des agents, nouvelle dependance...).
#
# Usage : sh scripts/mesure-memoire.sh   (images construites avant, IMAGE_TAG au choix)
#         Valeurs factices des secrets : exportees par l'appelant (comme pour la CI lint-compose)
set -eu
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
P=mesure-memoire
SERVICES="postgres qdrant keycloak-db keycloak backend backend-internal backend-worker backend-scheduler
    agents-api agents-worker frontend node-exporter postgres-exporter cadvisor"
dc() { docker compose -p "$P" --env-file .env.example -f docker-compose.yml -f docker-compose.prod.yml "$@"; }

nettoyer() { dc down -v --remove-orphans >/dev/null 2>&1 || true; }
trap nettoyer EXIT

echo "== Demarrage (projet jetable $P)"
# shellcheck disable=SC2086
dc up -d --no-build $SERVICES >/dev/null
i=0
while dc ps --format '{{.Health}}' | grep -qE 'starting|unhealthy'; do
    i=$((i + 1)); [ "$i" -lt 60 ] || { dc ps; echo "ECHEC : services pas prets en 10 minutes" >&2; exit 1; }
    sleep 10
done
dc ps --format '{{.Service}} {{.Status}}' | sed 's/^/  /'

echo "== Repos (2 minutes)"
sleep 120
# shellcheck disable=SC2046 # un identifiant par mot : decoupage voulu
repos=$(docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' $(dc ps -q))

echo "== Trafic : 500 requetes sur le backend, le frontend et les agents"
reseau_backend="${P}_backend-net"
reseau_frontend="${P}_frontend-net"
docker run --rm --network "$reseau_backend" --entrypoint sh alpine:3.22 -c '
    for i in $(seq 1 100); do
        wget -qO /dev/null http://backend:8080/up &
        wget -qO /dev/null --post-data "{\"email\":\"x$i@exemple.test\",\"password\":\"faux\"}" \
            --header "Content-Type: application/json" http://backend:8080/api/v1/users/login &
        wget -qO /dev/null http://agents-api:8080/health &
        wget -qO /dev/null http://agents-api:8080/metrics/ &
        [ $((i % 10)) = 0 ] && wait
    done; wait' >/dev/null 2>&1 || true
docker run --rm --network "$reseau_frontend" --entrypoint sh alpine:3.22 -c '
    for i in $(seq 1 100); do wget -qO /dev/null http://frontend:8080/ & [ $((i % 10)) = 0 ] && wait; done; wait' \
    >/dev/null 2>&1 || true
sleep 20

echo "== Resultats (Mo) : repos | maximum depuis le demarrage | limite actuelle"
for id in $(dc ps -q); do
    nom=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}}' "$id")
    r=$(echo "$repos" | awk -v n="$(docker inspect -f '{{.Name}}' "$id" | cut -c2-)" '$1 == n { print $2 }')
    pic=$(docker exec "$id" cat /sys/fs/cgroup/memory.peak 2>/dev/null || echo "")
    [ -n "$pic" ] && pic=$((pic / 1048576)) || pic="?"
    lim=$(docker inspect -f '{{.HostConfig.Memory}}' "$id")
    [ "$lim" = 0 ] && lim="aucune" || lim=$((lim / 1048576))
    printf '  %-20s %10s | %6s | %s\n' "$nom" "$r" "$pic" "$lim"
done | sort
