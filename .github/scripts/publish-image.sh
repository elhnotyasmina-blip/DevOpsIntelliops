#!/bin/sh
set -eu

COMPONENT="${1:?Missing component}"
LOCAL_IMAGE="${2:?Missing local image}"
IMAGE_TAG="${3:?Missing SHA tag}"
PUBLISH_TAG="${4:?Missing publication tag}"

case "$COMPONENT" in
    backend|frontend|agents|postgres) ;;
    *)
        echo "Invalid component" >&2
        exit 1
        ;;
esac

if ! printf '%s\n' "$IMAGE_TAG" | grep -Eq '^[a-f0-9]{8}$'; then
    echo "Invalid SHA tag" >&2
    exit 1
fi

if ! printf '%s\n' "$PUBLISH_TAG" | grep -Eq '^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$'; then
    echo "Invalid publication tag" >&2
    exit 1
fi

REGISTRY_IMAGE=registry.gitlab.com/yasmina-elhnot/intelliops

REMOTE_IMAGE="$REGISTRY_IMAGE/$COMPONENT"

echo "Publishing validated SHA image"

docker tag "$LOCAL_IMAGE" "$REMOTE_IMAGE:$IMAGE_TAG"
PUSH_OUTPUT=$(docker push "$REMOTE_IMAGE:$IMAGE_TAG")
printf '%s\n' "$PUSH_OUTPUT"

DIGEST=$(printf '%s\n' "$PUSH_OUTPUT" |
    sed -n 's/.*digest: \(sha256:[a-f0-9]\{64\}\).*/\1/p' |
    tail -n 1)

if ! printf '%s\n' "$DIGEST" | grep -Eq '^sha256:[a-f0-9]{64}$'; then
    echo "Unable to identify published image digest" >&2
    exit 1
fi

echo "Creating publication tag: $PUBLISH_TAG"

docker buildx imagetools create \
    --prefer-index=false \
    -t "$REMOTE_IMAGE:$PUBLISH_TAG" \
    "$REMOTE_IMAGE@$DIGEST"

echo "Publication completed"
