#!/usr/bin/env bash
# Indexe agents/knowledge/ dans la base vectorielle (module a implementer au livrable 2).
set -euo pipefail
docker compose exec agents-api python -m app.rag.seed