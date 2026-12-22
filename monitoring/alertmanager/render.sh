#!/bin/sh
# =============================================================================
# Point d'entree d'Alertmanager : genere sa configuration puis le demarre.
#
# Alertmanager ne lit pas les variables d'environnement : ce script complete le
# modele (alertmanager.yml.tmpl) avec les valeurs du .env, apres les avoir verifiees.
# Les secrets ne passent jamais par une variable : Alertmanager les lit lui-meme
# dans des fichiers (dossier ALERTMANAGER_SECRETS_DIR).
#
#   ALERT_SMTP_SMARTHOST    serveur email, hote:port          (obligatoire)
#   ALERT_EMAIL_FROM        expediteur                        (obligatoire)
#   ALERT_EMAIL_TO          destinataires, separes par ","    (obligatoire)
#   ALERT_SMTP_REQUIRE_TLS  true (defaut) ou false (Mailpit en dev seulement)
#   ALERT_SMTP_USERNAME     compte email ; si renseigne, mot de passe dans smtp_password
#
# Fichiers secrets optionnels (une option = un fichier present et non vide) :
#   smtp_password      mot de passe du compte email
#   teams_webhook_url  envoi en plus vers Microsoft Teams
#   watchdog_url       envoi de la sentinelle vers un service externe
#
# Usage : render.sh [options d'alertmanager]   ou   render.sh --verifier (CI)
# =============================================================================
set -eu

modele="${ALERTMANAGER_MODELE_DIR:-/etc/alertmanager/modele}/alertmanager.yml.tmpl"
secrets="${ALERTMANAGER_SECRETS_DIR:-/run/secrets/alertmanager}"
config="${ALERTMANAGER_CONFIG:-/tmp/alertmanager.yml}"

: "${ALERT_SMTP_SMARTHOST:?ALERT_SMTP_SMARTHOST manquant (serveur email, hote:port)}"
: "${ALERT_EMAIL_FROM:?ALERT_EMAIL_FROM manquant (expediteur des alertes)}"
: "${ALERT_EMAIL_TO:?ALERT_EMAIL_TO manquant (destinataires des alertes)}"
ALERT_SMTP_REQUIRE_TLS="${ALERT_SMTP_REQUIRE_TLS:-true}"
ALERT_SMTP_USERNAME="${ALERT_SMTP_USERNAME:-}"

# Les valeurs sont recopiees dans le YAML : seuls des caracteres sans danger sont acceptes
# (ni guillemet, ni retour a la ligne, ni caractere special de sed), sinon une valeur
# piegee pourrait ajouter sa propre configuration.
nl='
'
verifier() {
    case "$2" in
        *"$nl"*) echo "render.sh : $1 invalide (retour a la ligne)" >&2; exit 1 ;;
    esac
    if ! printf '%s' "$2" | grep -Eq "$3"; then
        echo "render.sh : $1 invalide" >&2
        exit 1
    fi
}
email='[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+'
verifier ALERT_SMTP_SMARTHOST "$ALERT_SMTP_SMARTHOST" '^[A-Za-z0-9.-]+:[0-9]+$'
verifier ALERT_EMAIL_FROM "$ALERT_EMAIL_FROM" "^$email\$"
verifier ALERT_EMAIL_TO "$ALERT_EMAIL_TO" "^$email(,$email)*\$"
verifier ALERT_SMTP_REQUIRE_TLS "$ALERT_SMTP_REQUIRE_TLS" '^(true|false)$'
verifier ALERTMANAGER_SECRETS_DIR "$secrets" '^/[A-Za-z0-9._/-]+$'
if [ -n "$ALERT_SMTP_USERNAME" ]; then
    verifier ALERT_SMTP_USERNAME "$ALERT_SMTP_USERNAME" '^[A-Za-z0-9._%+@-]+$'
fi

cp "$modele" "$config"

# Retire les lignes d'une option inactive
sans() {
    sed -i "/#si:$1\$/d" "$config"
}

if [ -n "$ALERT_SMTP_USERNAME" ]; then
    if [ ! -s "$secrets/smtp_password" ]; then
        echo "render.sh : ALERT_SMTP_USERNAME renseigne mais $secrets/smtp_password absent ou vide" >&2
        exit 1
    fi
else
    sans smtp_auth
fi
[ -s "$secrets/teams_webhook_url" ] || sans teams
[ -s "$secrets/watchdog_url" ] || sans watchdog

sed -i \
    -e "s|__SMTP_SMARTHOST__|$ALERT_SMTP_SMARTHOST|" \
    -e "s|__EMAIL_FROM__|$ALERT_EMAIL_FROM|" \
    -e "s|__EMAIL_TO__|$ALERT_EMAIL_TO|" \
    -e "s|__SMTP_REQUIRE_TLS__|$ALERT_SMTP_REQUIRE_TLS|" \
    -e "s|__SMTP_USERNAME__|$ALERT_SMTP_USERNAME|" \
    -e "s|__SECRETS__|$secrets|" \
    "$config"

if [ "${1:-}" = "--verifier" ]; then
    exec amtool check-config "$config"
fi

# Une seule instance : pas de mode cluster (port 9094 ferme)
exec /bin/alertmanager \
    --config.file="$config" \
    --storage.path=/alertmanager \
    --cluster.listen-address= \
    "$@"
