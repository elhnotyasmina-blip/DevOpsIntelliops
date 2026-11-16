#!/bin/sh
set -e

# Les commandes artisan s'exécutent avec l'utilisateur de l'application (pas root)
artisan() { runuser -u www-data -- php artisan "$@"; }

# Caches Laravel : calculés au démarrage, quand les variables d'environnement sont connues
if [ "${LARAVEL_CACHE:-false}" = "true" ]; then
  artisan config:cache
  artisan route:cache
  artisan view:cache
fi

exec "$@"