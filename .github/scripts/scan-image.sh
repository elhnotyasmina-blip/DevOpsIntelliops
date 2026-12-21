#!/bin/sh
set -eu

COMPONENT="${1:?Missing component}"
IMAGE="${2:?Missing image}"

case "$COMPONENT" in
    backend|frontend|agents|postgres) ;;
    *)
        echo "Invalid component: $COMPONENT" >&2
        exit 1
        ;;
esac

: "${TRIVY_IMAGE:?Missing TRIVY_IMAGE}"

ROOT=$(pwd)
REPORTS="$ROOT/security-reports"
CACHE_DIR="$ROOT/.trivycache"

mkdir -p "$REPORTS" "$CACHE_DIR"

run_trivy() {
    docker run --rm \
        -v /var/run/docker.sock:/var/run/docker.sock \
        -v "$CACHE_DIR:/root/.cache/trivy" \
        -v "$REPORTS:/reports" \
        -v "$ROOT/.trivyignore.yaml:/trivyignore.yaml:ro" \
        "$TRIVY_IMAGE" "$@"
}

[ -f "$ROOT/.trivyignore.yaml" ] || {
    echo "Missing .trivyignore.yaml (update the branch from dev)" >&2
    exit 1
}

echo "Generating full vulnerability report"

run_trivy image \
    --image-src docker \
    --scanners vuln \
    --format json \
    --output "/reports/trivy-$COMPONENT.json" \
    --exit-code 0 \
    "$IMAGE"

echo "Displaying HIGH and CRITICAL vulnerabilities"

run_trivy image \
    --image-src docker \
    --severity HIGH,CRITICAL \
    --exit-code 0 \
    "$IMAGE"

# Blocking gate. Exceptions: .trivyignore.yaml only, with a reason and an end date
echo "Checking fixable HIGH and CRITICAL vulnerabilities"

run_trivy image \
    --image-src docker \
    --scanners vuln \
    --severity HIGH,CRITICAL \
    --ignore-unfixed \
    --ignorefile /trivyignore.yaml \
    --exit-code 1 \
    "$IMAGE"

echo "Trivy security gate passed"
