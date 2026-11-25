#!/usr/bin/env bash
# Usage: ./scripts/simulate_event.sh scripts/samples/docker_oom.json
# NB : l'endpoint /events sera implemente au livrable 2.
set -euo pipefail
API="${AGENTS_API_URL:-http://localhost:8000}"
FILE="${1:-scripts/samples/docker_oom.json}"
curl -fsS -X POST "$API/events" -H "Content-Type: application/json" -d @"$FILE"
echo