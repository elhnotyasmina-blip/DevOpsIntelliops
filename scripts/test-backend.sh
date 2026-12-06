#!/bin/sh
# =============================================================================
# Tests Backend sur un PostgreSQL jetable.
#
#   make test-backend
#   sh scripts/test-backend.sh intelliops/backend:test
#
# Utilisable en local et en CI (Docker-in-Docker).
# Ne touche jamais la base de developpement.
# =============================================================================
set -eu

export MSYS_NO_PATHCONV=1

ROOT=$(cd "$(dirname "$0")/.." && { pwd -W 2>/dev/null || pwd; })

IMAGE="${1:-intelliops/backend:test}"
NETWORK="intelliops-backend-test-net-$$"
DB_NAME="intelliops-backend-test-db-$$"
BACKEND_NAME="intelliops-backend-test-$$"

POSTGRES_IMAGE=$(sed -n 's/^ *image: *\(postgres:[^ ]*\).*/\1/p' "$ROOT/docker-compose.yml" | head -n 1)

[ -n "$POSTGRES_IMAGE" ] || {
    echo "Image postgres introuvable dans docker-compose.yml" >&2
    exit 1
}
# Fonction appelee automatiquement par le trap EXIT.
# shellcheck disable=SC2329
cleanup() {
    docker rm -fv "$BACKEND_NAME" >/dev/null 2>&1 || true
    docker rm -fv "$DB_NAME" >/dev/null 2>&1 || true
    docker network rm "$NETWORK" >/dev/null 2>&1 || true
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "Creation du reseau de test"
docker network create "$NETWORK" >/dev/null

echo "PostgreSQL jetable : $POSTGRES_IMAGE"

docker create \
    --name "$DB_NAME" \
    --network "$NETWORK" \
    --network-alias intelliops-postgres-test \
    -e POSTGRES_USER=intelliops_test_admin \
    -e POSTGRES_PASSWORD=test_admin_password \
    -e POSTGRES_DB=intelliops_test \
    -e BACKEND_DB_PASSWORD=test_backend_password \
    -e AGENTS_DB_PASSWORD=test_agents_password \
    "$POSTGRES_IMAGE" >/dev/null

docker cp "$ROOT/infra/postgres/init/." "$DB_NAME:/docker-entrypoint-initdb.d/"
docker start "$DB_NAME" >/dev/null

tries=0

until docker logs "$DB_NAME" 2>&1 | grep -q "PostgreSQL init process complete" \
    && docker exec "$DB_NAME" pg_isready -q -h 127.0.0.1 -U intelliops_test_admin -d intelliops_test; do

    if [ "$(docker inspect -f '{{.State.Running}}' "$DB_NAME")" != "true" ]; then
        echo "L'initialisation de PostgreSQL a echoue" >&2
        docker logs "$DB_NAME" >&2
        exit 1
    fi

    tries=$((tries + 1))

    if [ "$tries" -ge 60 ]; then
        echo "PostgreSQL n'est pas pret apres 60 s" >&2
        docker logs "$DB_NAME" >&2
        exit 1
    fi

    sleep 1
done

echo "PostgreSQL pret"

echo "Execution de la chaine qualite Backend"

STATUS=0

docker run \
    --name "$BACKEND_NAME" \
    --network "$NETWORK" \
    -e APP_ENV=testing \
    "$IMAGE" || STATUS=$?

# Recuperation du rapport avant suppression du conteneur.
mkdir -p "$ROOT/reports/backend"

docker cp "$BACKEND_NAME:/reports/." "$ROOT/reports/backend/" || {
    echo "Rapports Backend indisponibles" >&2

    if [ "$STATUS" -eq 0 ]; then
        STATUS=1
    fi
}

exit "$STATUS"