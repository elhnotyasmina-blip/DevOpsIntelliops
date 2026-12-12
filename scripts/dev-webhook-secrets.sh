#!/bin/sh
# Secrets de dev des 9 sources (make webhooks-dev-secrets). Un secret existant n'est jamais remplace.
# En production, chaque secret est cree avec l'outil : docs/architecture/sources.md
set -eu
umask 077
DOSSIER=$(cd "$(dirname "$0")/.." && pwd)/secrets/webhooks
mkdir -p "$DOSSIER"
manquantes=
for source in gitlab jenkins sonarqube trivy zap docker kubernetes prometheus linux_logs; do
    [ -s "$DOSSIER/$source" ] || manquantes="$manquantes $source"
done
[ -n "$manquantes" ] || { echo "Secrets de dev deja presents"; exit 0; }

# shellcheck disable=SC2016 # lu par le shell du conteneur
secrets=$(docker run --rm alpine:3.22 sh -c \
    'for i in 1 2 3 4 5 6 7 8 9; do echo "whsec_$(head -c 32 /dev/urandom | base64)"; done')
# shellcheck disable=SC2086 # un mot par secret (base64 : aucun caractere special)
set -- $secrets
for source in $manquantes; do
    printf '%s\n' "$1" > "$DOSSIER/$source"
    shift
done
echo "Secrets de dev crees :$manquantes"
