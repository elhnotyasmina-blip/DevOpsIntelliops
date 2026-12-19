#!/bin/sh
set -eu

COMPONENT="${1:?Missing component}"

case "$COMPONENT" in
    backend|frontend|agents) ;;
    *)
        echo "Invalid component: $COMPONENT" >&2
        exit 1
        ;;
esac

IMAGE="intelliops/$COMPONENT:test"
CONTAINER="test-$COMPONENT-$$"

# Called indirectly by the EXIT trap.
# shellcheck disable=SC2329
cleanup() {
    docker rm -fv "$CONTAINER" >/dev/null 2>&1 || true
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

mkdir -p "$COMPONENT/reports"

CACHE_MODE="${CACHE_MODE:-none}"
CACHE_REF="registry.gitlab.com/yasmina-elhnot/intelliops/$COMPONENT/cache:test"

set -- --target test --load -t "$IMAGE"

case "$CACHE_MODE" in
    none)
        ;;
    read)
        set -- "$@" \
            --cache-from "type=registry,ref=$CACHE_REF"
        ;;
    write)
        set -- "$@" \
            --cache-from "type=registry,ref=$CACHE_REF" \
            --cache-to "type=registry,ref=$CACHE_REF,mode=max,image-manifest=true,oci-mediatypes=true"
        ;;
    *)
        echo "Invalid cache mode: $CACHE_MODE" >&2
        exit 1
        ;;
esac

docker buildx build "$@" "$COMPONENT"

STATUS=0

if [ "$COMPONENT" = "backend" ]; then
    sh scripts/test-backend.sh "$IMAGE" || STATUS=$?

    cp -r reports/backend/. backend/reports/ || {
        echo "Backend reports unavailable" >&2
        [ "$STATUS" -ne 0 ] || STATUS=1
    }
else
    docker run --name "$CONTAINER" "$IMAGE" || STATUS=$?

    docker cp "$CONTAINER:/reports/." "$COMPONENT/reports/" || {
        echo "Test reports unavailable" >&2
        [ "$STATUS" -ne 0 ] || STATUS=1
    }
fi

exit "$STATUS"
