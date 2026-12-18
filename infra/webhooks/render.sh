#!/bin/sh
# =============================================================================
# Ouvre les sources de WEBHOOK_SOURCES, et elles seules, puis demarre nginx.
#
#   WEBHOOK_SOURCES="gitlab trivy=any prometheus=203.0.113.7,198.51.100.0/24"
#
#   gitlab          adresses de GitLab.com (gitlab-ips.conf)
#   source=IP,IP    ces adresses seulement
#   source=any      toutes les adresses : sources a signature seulement (runners de CI sans
#                   adresse fixe). Refuse pour un simple jeton, qui peut etre rejoue.
#
# Une valeur douteuse arrete le demarrage : mieux vaut ferme que mal ouvert.
# "--verifier" : genere et verifie sans demarrer.
# =============================================================================
set -eu
set -f   # pas de remplacement de "*" par des noms de fichiers

MODELE_DIR=${WEBHOOK_MODELE_DIR:-/etc/nginx/webhooks}
SORTIE=/tmp/webhooks
erreur() { echo "webhook-gateway : $1" >&2; exit 1; }

mkdir -p "$SORTIE"
: > "$SORTIE/geo.conf"
: > "$SORTIE/locations.conf"
vues=" "

for element in ${WEBHOOK_SOURCES:-}; do
    source=${element%%=*}
    case $source in
        gitlab|jenkins|trivy|zap|sonarqube) preuve=signature ;;
        prometheus|docker|kubernetes|linux_logs) preuve=jeton ;;
        *) erreur "source inconnue dans WEBHOOK_SOURCES : $source" ;;
    esac
    case $vues in *" $source "*) erreur "source en double : $source" ;; esac
    vues="$vues$source "

    case $element in
        gitlab) ips=gitlab.com ;;
        *=?*) ips=${element#*=} ;;
        *) erreur "$source : adresses IP manquantes ($source=IP,IP)" ;;
    esac

    {
        echo "geo \$autorisee_$source {"
        echo "    default 0;"
        case $ips in
            gitlab.com) echo "    include $MODELE_DIR/gitlab-ips.conf;" ;;
            any)
                [ "$preuve" = signature ] \
                    || erreur "$source : \"any\" interdit, son jeton peut etre rejoue. Indiquer des adresses"
                echo "    0.0.0.0/0 1;"
                echo "    ::/0 1;" ;;
            *)
                for ip in $(echo "$ips" | tr ',' ' '); do
                    case $ip in
                        */0) erreur "$source : $ip ouvre a toutes les adresses" ;;
                        *[!0-9a-fA-F.:/]*) erreur "$source : adresse invalide" ;;
                    esac
                    echo "    $ip 1;"
                done ;;
        esac
        echo "}"
    } >> "$SORTIE/geo.conf"

    cat >> "$SORTIE/locations.conf" <<CONF
location = /ingest/$source {
    if (\$autorisee_$source = 0) { return 403; }
    set \$chemin /ingest/$source;
    include $MODELE_DIR/relais.conf;
}
CONF
done

[ "$vues" != " " ] || erreur "WEBHOOK_SOURCES est vide : aucune source a ouvrir"
echo "webhook-gateway : sources ouvertes :$vues"

if [ "${1:-}" = --verifier ]; then
    exec nginx -t
fi
exec nginx -g 'daemon off;'
