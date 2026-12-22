#!/bin/sh
set -eu

MR_IID="${1:?Missing MR IID}"
SHA="${2:?Missing commit SHA}"
STATE="${3:?Missing status}"

: "${GITLAB_TOKEN:?Missing GitLab token}"
: "${GITHUB_SERVER_URL:?}"
: "${GITHUB_REPOSITORY:?}"
: "${GITHUB_RUN_ID:?}"

printf '%s\n' "$MR_IID" | grep -Eq '^[1-9][0-9]*$'
printf '%s\n' "$SHA" | grep -Eq '^[a-f0-9]{40}$'

case "$STATE" in
    pending|running|success|failed|canceled) ;;
    *) exit 1 ;;
esac

API="https://gitlab.com/api/v4"
PROJECT="yasmina-elhnot%2Fintelliops"

MR=$(curl --fail --silent --show-error \
    --max-time 30 \
    --header "PRIVATE-TOKEN: $GITLAB_TOKEN" \
    "$API/projects/$PROJECT/merge_requests/$MR_IID")

CURRENT_SHA=$(printf '%s' "$MR" | jq -r '.sha')
MR_STATE=$(printf '%s' "$MR" | jq -r '.state')
DRAFT=$(printf '%s' "$MR" | jq -r '.draft')
SOURCE=$(printf '%s' "$MR" | jq -r '.source_branch')
TARGET=$(printf '%s' "$MR" | jq -r '.target_branch')

if [ "$CURRENT_SHA" != "$SHA" ] ||
   [ "$MR_STATE" != "opened" ] ||
   [ "$DRAFT" != "false" ]; then
    echo "MR changed: status update skipped"
    exit 0
fi

case "$TARGET" in
    dev|main) ;;
    *) exit 1 ;;
esac

printf '%s' "$MR" |
    jq -e '.source_project_id == .target_project_id' >/dev/null

RUN_URL="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"

RESPONSE=$(mktemp)
trap 'rm -f "$RESPONSE"' EXIT

for ATTEMPT in 1 2 3; do
    HTTP_CODE=$(curl --silent --show-error \
        --max-time 30 \
        --output "$RESPONSE" \
        --write-out '%{http_code}' \
        --request POST \
        --header "PRIVATE-TOKEN: $GITLAB_TOKEN" \
        --data-urlencode "state=$STATE" \
        --data-urlencode "name=github-actions/mr-$MR_IID" \
        --data-urlencode "ref=$SOURCE" \
        --data-urlencode "target_url=$RUN_URL" \
        --data-urlencode "description=GitHub Actions: $STATE" \
        "$API/projects/$PROJECT/statuses/$SHA")

    case "$HTTP_CODE" in
        201)
            echo "GitLab status updated: $STATE"
            exit 0
            ;;
        409)
            echo "Concurrent status update: attempt $ATTEMPT"
            sleep 3
            ;;
        *)
            echo "GitLab API returned HTTP $HTTP_CODE" >&2
            exit 1
            ;;
    esac
done

echo "Unable to update GitLab status" >&2
exit 1
