#!/bin/sh
set -eu

BASE="${1:?Missing base reference}"
HEAD="${2:?Missing head reference}"

CHANGES=$(mktemp)
trap 'rm -f "$CHANGES"' EXIT

git diff --name-only --no-renames "$BASE" "$HEAD" > "$CHANGES"

emit() {
    if grep -Eq "$2" "$CHANGES"; then
        printf '%s=true\n' "$1"
    else
        printf '%s=false\n' "$1"
    fi
}

emit backend '^(backend/|ci/backend\.yml$|ci/templates\.yml$|\.github/)'

emit backend_test '^(backend/|ci/backend\.yml$|ci/templates\.yml$|scripts/test-backend\.sh$|infra/postgres/init/|docker-compose\.yml$|\.github/)'

emit frontend '^(frontend/|ci/frontend\.yml$|ci/templates\.yml$|\.github/)'

emit agents '^(agents/|ci/agents\.yml$|ci/templates\.yml$|\.github/)'

emit postgres '^(infra/postgres/|scripts/test-sauvegarde\.sh$|ci/postgres\.yml$|ci/templates\.yml$|\.github/)'

emit edge '^(infra/edge/|scripts/test-edge\.sh$|scripts/test-edge/|scripts/edge-certificat\.sh$|frontend/docker/nginx\.conf$|docker-compose\.yml$|docker-compose\.prod\.yml$|ci/infra\.yml$|\.github/)'

emit zap '^(frontend/|infra/edge/|infra/zap/|scripts/test-zap\.sh$|scripts/test-zap/|scripts/test-edge/|scripts/edge-certificat\.sh$|docker-compose\.yml$|docker-compose\.prod\.yml$|ci/infra\.yml$|\.github/)'

emit audit_backend '^(backend/composer\.lock$|ci/backend\.yml$|\.github/)'

emit audit_frontend '^(frontend/package-lock\.json$|ci/frontend\.yml$|\.github/)'

emit audit_agents '^(agents/requirements\.lock$|agents/audit-exceptions\.txt$|ci/agents\.yml$|\.github/)'

emit compose '^(docker-compose[^/]*\.yml$|\.env\.example$|ci/infra\.yml$|\.github/|infra/webhooks/|scripts/(test-webhooks\.sh|send_webhook\.py|check_webhooks\.py)$|scripts/samples/webhooks/|agents/app/(security|api)/|monitoring/compose/)'

emit shell '(\.sh$|^ci/infra\.yml$|^\.github/|^monitoring/)'

emit database '^(infra/postgres/|scripts/test-db\.sh$|scripts/test-sauvegarde\.sh$|docker-compose\.yml$|ci/infra\.yml$|\.github/)'

emit api '^(docs/openapi\.yaml$|docs/api/|ci/infra\.yml$|\.github/)'

emit iac '((^|/)Dockerfile$|^k8s/|^infra/|^monitoring/|^ci/infra\.yml$|^\.github/)'
