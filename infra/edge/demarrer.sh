#!/bin/sh
# =============================================================================
# Demarrage du portier HTTPS (Traefik) : verifie la configuration, puis lance Traefik.
# Monte en lecture seule dans le conteneur (docker-compose.prod.yml, service "traefik").
# Guide : docs/architecture/https.md
#
# Certificats (EDGE_CERTIFICATS) :
#   acme     (defaut) Let's Encrypt, verification par le DNS, renouvellement automatique.
#            EDGE_ACME_EMAIL, EDGE_DNS_FOURNISSEUR (nom du fournisseur pour Traefik : cloudflare,
#            ovh, route53...), EDGE_DNS_VARIABLE (variable du jeton chez ce fournisseur, par
#            exemple CF_DNS_API_TOKEN), jeton dans /run/secrets/edge/dns_token.
#   fichiers certificats deposes : /run/secrets/edge/prod.crt et prod.key (domaines app et
#            hooks), staging.crt et staging.key (domaines staging et hooks staging).
#            Certificat de l'entreprise, ou notre autorite de test (scripts/edge-certificat.sh).
#
# Toute erreur arrete le demarrage : jamais de portier a moitie configure.
# =============================================================================
set -eu
echec() { echo "portier HTTPS : $*" >&2; exit 1; }
secrets=/run/secrets/edge

domaine_valide() { echo "$1" | grep -qxE '[a-z0-9]([a-z0-9.-]*[a-z0-9])?'; }
[ -n "${EDGE_APP_DOMAINE:-}" ] || echec "EDGE_APP_DOMAINE manquant (nom de l'application, par exemple app.entreprise.com)"
for v in EDGE_APP_DOMAINE EDGE_STAGING_DOMAINE EDGE_HOOKS_DOMAINE EDGE_HOOKS_STAGING_DOMAINE; do
    eval "d=\${$v:-}"
    # shellcheck disable=SC2154 # d est defini par eval
    [ -z "$d" ] || domaine_valide "$d" || echec "$v invalide : \"$d\" (minuscules, chiffres, points, tirets)"
done
# Un nom pris deux fois enverrait les messages de la production au staging (ou l'inverse)
if [ -n "${EDGE_HOOKS_STAGING_DOMAINE:-}" ]; then
    for d in "$EDGE_APP_DOMAINE" "${EDGE_STAGING_DOMAINE:-}" "${EDGE_HOOKS_DOMAINE:-}"; do
        [ "$d" != "$EDGE_HOOKS_STAGING_DOMAINE" ] \
            || echec "EDGE_HOOKS_STAGING_DOMAINE doit etre different des autres noms : \"$d\""
    done
fi
# Adresses autorisees pour staging : liste d'IP ou de plages, separees par des virgules
echo "${EDGE_STAGING_IP_AUTORISEES:-}" | grep -qxE '[0-9a-fA-F:./, ]*' \
    || echec "EDGE_STAGING_IP_AUTORISEES invalide (exemple : 10.8.0.0/24,203.0.113.7)"
echo "${EDGE_HTTPS_PORT:-443}" | grep -qxE '[0-9]{1,5}' || echec "EDGE_HTTPS_PORT invalide"

lisible() { [ -f "$1" ] && [ -s "$1" ] && [ -r "$1" ]; }

set -- traefik \
    --global.checknewversion=false \
    --global.sendanonymoususage=false \
    --log.level=INFO \
    --accesslog=true \
    --accesslog.fields.headers.defaultmode=drop \
    --ping=true \
    --ping.entrypoint=ping \
    --entrypoints.ping.address=127.0.0.1:8082 \
    --entrypoints.web.address=:8080 \
    --entrypoints.web.http.redirections.entrypoint.to=":${EDGE_HTTPS_PORT:-443}" \
    --entrypoints.web.http.redirections.entrypoint.scheme=https \
    --entrypoints.web.http.redirections.entrypoint.permanent=true \
    --entrypoints.websecure.address=:8443 \
    --entrypoints.websecure.http.tls=true \
    --entrypoints.websecure.http.middlewares=securite@file \
    --providers.file.filename=/etc/traefik/routes.yml

case "${EDGE_CERTIFICATS:-acme}" in
    acme)
        [ -n "${EDGE_ACME_EMAIL:-}" ] || echec "EDGE_ACME_EMAIL manquant (adresse de contact pour Let's Encrypt)"
        echo "${EDGE_DNS_FOURNISSEUR:-}" | grep -qxE '[a-z0-9]+' || echec "EDGE_DNS_FOURNISSEUR manquant ou invalide (cloudflare, ovh, route53...)"
        echo "${EDGE_DNS_VARIABLE:-}" | grep -qxE '[A-Z][A-Z0-9_]*' || echec "EDGE_DNS_VARIABLE manquant ou invalide (par exemple CF_DNS_API_TOKEN)"
        lisible "$secrets/dns_token" || echec "$secrets/dns_token absent ou vide (jeton du fournisseur DNS, secrets/README.md)"
        # Jeton lu dans un fichier par Traefik (variable <NOM>_FILE) : jamais dans les variables
        export "${EDGE_DNS_VARIABLE}_FILE=$secrets/dns_token"
        set -- "$@" \
            --certificatesresolvers.le.acme.email="$EDGE_ACME_EMAIL" \
            --certificatesresolvers.le.acme.storage=/data/acme.json \
            --certificatesresolvers.le.acme.caserver="${EDGE_ACME_SERVEUR:-https://acme-v02.api.letsencrypt.org/directory}" \
            --certificatesresolvers.le.acme.dnschallenge.provider="$EDGE_DNS_FOURNISSEUR"
        ;;
    fichiers)
        for f in prod.crt prod.key; do
            lisible "$secrets/$f" || echec "$secrets/$f absent ou vide (secrets/README.md)"
        done
        if [ -n "${EDGE_STAGING_DOMAINE:-}${EDGE_HOOKS_STAGING_DOMAINE:-}" ]; then
            for f in staging.crt staging.key; do
                lisible "$secrets/$f" || echec "$secrets/$f absent ou vide (EDGE_STAGING_DOMAINE ou EDGE_HOOKS_STAGING_DOMAINE est renseigne)"
            done
        fi
        ;;
    *) echec "EDGE_CERTIFICATS invalide : \"${EDGE_CERTIFICATS}\" (acme ou fichiers)" ;;
esac

exec "$@"
