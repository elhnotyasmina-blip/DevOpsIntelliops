#!/bin/sh
# =============================================================================
# Tests de la base PostgreSQL (journal d'audit) sur un PostgreSQL JETABLE.
#
#   make test-db        (ou : sh scripts/test-db.sh)
#
# 1. cree un conteneur postgres (meme image que docker-compose.yml), sans volume ;
# 2. y copie infra/postgres/init (initialisation reelle : roles, schemas, audit)
#    et infra/postgres/tests ;
# 3. lance les tests, puis supprime le conteneur, meme en cas d'echec.
#
# Ne touche jamais la base de developpement. Fonctionne aussi en CI (Docker-in-Docker) :
# "docker cp" plutot qu'un montage de dossier, que le daemon distant ne verrait pas.
# =============================================================================
set -eu

# Windows (Git Bash) : chemins de l'hote au format C:/..., chemins du conteneur
# (/tests...) laisses tels quels. Sans effet sous Linux et en CI.
export MSYS_NO_PATHCONV=1
ROOT=$(cd "$(dirname "$0")/.." && { pwd -W 2>/dev/null || pwd; })
NAME="intelliops-test-db-$$"
# Meme image que la vraie base : une seule version a maintenir
IMAGE=$(sed -n 's/^ *image: *\(postgres:[^ ]*\).*/\1/p' "$ROOT/docker-compose.yml" | head -n 1)
[ -n "$IMAGE" ] || { echo "Image postgres introuvable dans docker-compose.yml" >&2; exit 1; }

cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT INT TERM

echo "PostgreSQL jetable : $IMAGE"
# Mots de passe factices : conteneur ephemere, jamais publie sur le reseau
docker create --name "$NAME" \
    -e POSTGRES_USER=intelliops \
    -e POSTGRES_PASSWORD=test-only \
    -e POSTGRES_DB=intelliops_test \
    -e BACKEND_DB_PASSWORD=test-only \
    -e AGENTS_DB_PASSWORD=test-only \
    "$IMAGE" >/dev/null
docker cp "$ROOT/infra/postgres/init/." "$NAME:/docker-entrypoint-initdb.d/"
docker cp "$ROOT/infra/postgres/tests" "$NAME:/tests"
docker start "$NAME" >/dev/null

# Pret = initialisation terminee ET serveur definitif demarre. Pendant l'initialisation,
# l'image lance un serveur temporaire sans TCP : on teste donc par TCP (127.0.0.1).
tries=0
until docker logs "$NAME" 2>&1 | grep -q "PostgreSQL init process complete" \
    && docker exec "$NAME" pg_isready -q -h 127.0.0.1 -U intelliops -d intelliops_test; do
    if [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" != "true" ]; then
        echo "L'initialisation de PostgreSQL a echoue :" >&2
        docker logs "$NAME" >&2
        exit 1
    fi
    tries=$((tries + 1))
    if [ "$tries" -ge 60 ]; then
        echo "PostgreSQL n'est pas pret apres 60 s" >&2
        docker logs "$NAME" >&2
        exit 1
    fi
    sleep 1
done

docker exec "$NAME" sh /tests/audit_test.sh
