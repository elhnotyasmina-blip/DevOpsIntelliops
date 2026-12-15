#!/bin/sh
# =============================================================================
# Tests du monitoring, sans rien demarrer de durable :
#
#   make test-monitoring        (ou : sh scripts/test-monitoring.sh)
#
# 1. Prometheus : configuration et regles d'alerte valides (promtool) ;
# 2. regles d'alerte : chaque alerte sonne quand il faut, et pas avant (tests/*.test.yml) ;
# 3. Alertmanager : configuration generee valide (dev : Mailpit ; prod : compte email, Teams,
#    sentinelle) et valeurs piegees refusees par render.sh ;
# 4. tableaux de bord : JSON valide, source de donnees "prometheus" (uid fixe).
#
# Memes images que docker-compose.yml. La CI fait les memes verifications (ci/infra.yml).
# =============================================================================
set -eu

export MSYS_NO_PATHCONV=1
ROOT=$(cd "$(dirname "$0")/.." && { pwd -W 2>/dev/null || pwd; })
image() { sed -n "s|^ *image: *\($1:[^ ]*\).*|\1|p" "$ROOT/docker-compose.yml" | head -n 1; }
PROMETHEUS=$(image prom/prometheus)
ALERTMANAGER=$(image prom/alertmanager)
[ -n "$PROMETHEUS" ] && [ -n "$ALERTMANAGER" ] || { echo "Images introuvables dans docker-compose.yml" >&2; exit 1; }

echo "== Prometheus : configuration et regles ($PROMETHEUS)"
docker run --rm --entrypoint promtool -v "$ROOT/monitoring/prometheus:/etc/prometheus:ro" \
    "$PROMETHEUS" check config /etc/prometheus/prometheus.yml
echo "== Regles d'alerte : tests"
docker run --rm --entrypoint promtool -v "$ROOT/monitoring/prometheus:/etc/prometheus:ro" \
    "$PROMETHEUS" test rules /etc/prometheus/tests/alerts.test.yml /etc/prometheus/tests/production.test.yml \
    /etc/prometheus/tests/vm.test.yml

echo "== Production sur plusieurs VM : Prometheus central et collecteurs"
docker run --rm --entrypoint promtool -v "$ROOT/monitoring:/m:ro" "$PROMETHEUS" \
    check config --syntax-only /m/prometheus/central.yml
for vm in app data llm; do
    docker run --rm --entrypoint promtool -v "$ROOT/monitoring:/m:ro" "$PROMETHEUS" \
        check config --agent --syntax-only "/m/collecteurs/$vm.yml"
done
# Les collecteurs lisent les memes cibles que prometheus.yml : une cible modifiee d'un seul
# cote serait surveillee en dev et oubliee en production
bloc() { awk -v j="  - job_name: $2" '$0==j{p=1;print;next} p&&(/^  - /||/^  #/||/^$/){exit} p' "$1"; }
for couple in app:backend-internal app:backend-public app:agents data:postgres \
    app:cadvisor app:node data:cadvisor data:node llm:cadvisor llm:node; do
    vm=${couple%%:*}; job=${couple#*:}
    attendu=$(bloc "$ROOT/monitoring/prometheus/prometheus.yml" "$job")
    if [ -z "$attendu" ] || [ "$attendu" != "$(bloc "$ROOT/monitoring/collecteurs/$vm.yml" "$job")" ]; then
        echo "ECHEC : cible $job differente entre prometheus.yml et collecteurs/$vm.yml" >&2
        exit 1
    fi
done
echo "  ok    memes cibles que prometheus.yml"

AM="docker run --rm --entrypoint /bin/sh -v $ROOT/monitoring/alertmanager:/etc/alertmanager/modele:ro"
RENDER=/etc/alertmanager/modele/render.sh

echo "== Alertmanager : configuration de dev (Mailpit) ($ALERTMANAGER)"
$AM -e ALERT_SMTP_SMARTHOST=mailpit:1025 -e ALERT_SMTP_REQUIRE_TLS=false \
    -e ALERT_EMAIL_FROM=alertmanager@intelliops.local -e ALERT_EMAIL_TO=exploitation@intelliops.local \
    "$ALERTMANAGER" "$RENDER" --verifier

echo "== Alertmanager : configuration de prod complete (compte email, Teams, sentinelle)"
$AM -e ALERT_SMTP_SMARTHOST=smtp.example.com:587 -e ALERT_EMAIL_FROM=alertes@example.com \
    -e ALERT_EMAIL_TO=a@example.com,b@example.com -e ALERT_SMTP_USERNAME=alertes@example.com \
    -e ALERTMANAGER_SECRETS_DIR=/tmp/secrets "$ALERTMANAGER" -c "
        mkdir /tmp/secrets && echo factice > /tmp/secrets/smtp_password \
        && echo https://example.com/teams > /tmp/secrets/teams_webhook_url \
        && echo https://example.com/ping > /tmp/secrets/watchdog_url \
        && $RENDER --verifier"

echo "== Alertmanager : valeurs piegees ou manquantes refusees"
refuse() {
    description=$1
    shift
    if $AM -e ALERT_SMTP_SMARTHOST=smtp.example.com:587 -e ALERT_EMAIL_FROM=alertes@example.com \
        "$@" "$ALERTMANAGER" "$RENDER" --verifier >/dev/null 2>&1; then
        echo "ECHEC : accepte alors que $description" >&2
        exit 1
    fi
    echo "  ok    refuse : $description"
}
refuse "destinataire manquant"
refuse "guillemet (injection YAML)" -e "ALERT_EMAIL_TO=a@example.com', evil: '1"
refuse "retour a la ligne" -e "ALERT_EMAIL_TO=a@example.com
b@example.com"
refuse "caractere special de sed" -e "ALERT_EMAIL_TO=a@example.com|x"
refuse "TLS ni true ni false" -e ALERT_EMAIL_TO=a@example.com -e ALERT_SMTP_REQUIRE_TLS=oui
refuse "compte email sans fichier de mot de passe" -e ALERT_EMAIL_TO=a@example.com -e ALERT_SMTP_USERNAME=alertes

echo "== Tableaux de bord : JSON valide, source de donnees fixe"
# Premier Python qui fonctionne (sous Windows, "python3" peut etre un raccourci vers le Store)
PY=
for candidat in python3 python; do
    if "$candidat" -c 'import json' >/dev/null 2>&1; then PY=$candidat; break; fi
done
for f in "$ROOT"/monitoring/grafana/provisioning/dashboards/*.json; do
    nom=$(basename "$f")
    if ! grep -q '"uid": "prometheus"' "$f"; then
        echo "ECHEC : $nom n'utilise pas la source de donnees uid \"prometheus\"" >&2
        exit 1
    fi
    # Export "for sharing externally" : source remplacee par une variable que le chargement
    # automatique ne sait pas lire, les graphiques seraient vides
    # shellcheck disable=SC2016 # recherche du texte litteral ${DS_
    if grep -qF '${DS_' "$f"; then
        echo "ECHEC : $nom exporte avec \"Export for sharing externally\"" >&2
        exit 1
    fi
    if [ -n "$PY" ] && ! "$PY" -m json.tool "$f" >/dev/null; then
        echo "ECHEC : $nom n'est pas un JSON valide" >&2
        exit 1
    fi
    echo "  ok    $nom"
done
[ -n "$PY" ] || echo "  (python absent : validite JSON non verifiee ici, elle l'est en CI)"

echo
echo "Tous les tests du monitoring passent"
