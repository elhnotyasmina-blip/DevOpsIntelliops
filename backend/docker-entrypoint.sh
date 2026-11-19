#!/bin/sh
set -e

# Caches Laravel : calcules au demarrage, quand les variables d'environnement sont connues.
# Active en production (LARAVEL_CACHE=true) ; en dev le code change, on ne cache rien.
if [ "${LARAVEL_CACHE:-false}" = "true" ]; then
  php artisan config:cache
  php artisan route:cache
  php artisan view:cache
  php artisan event:cache
fi

exec "$@"
