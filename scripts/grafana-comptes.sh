#!/bin/sh
# =============================================================================
# Comptes Grafana nominatifs (production), d'apres monitoring/grafana/comptes.txt :
#
#   sh scripts/grafana-comptes.sh                     cree les comptes manquants, applique les roles
#   sh scripts/grafana-comptes.sh --desactiver NOM    desactive un compte et ferme ses sessions
#
# A lancer sur la machine de Grafana (vm-monitoring), Grafana demarre. Passe par l'API de
# Grafana depuis SON conteneur, avec le compte admin : le mot de passe admin ne quitte jamais
# le conteneur. Plusieurs Grafana sur la machine : GRAFANA_CONTENEUR=<nom du conteneur>.
#
# Nouveau compte : mot de passe aleatoire dans secrets/grafana/comptes/<nom> (lisible par
# vous seul), jamais affiche. Le remettre a la personne sans email ni message ; elle le
# change a la premiere connexion (Profil > Changer le mot de passe), puis on efface le fichier.
# Un compte existant n'est jamais modifie, sauf son role.
# =============================================================================
set -eu
umask 077
cd "$(dirname "$0")/.."
liste=monitoring/grafana/comptes.txt
dossier=secrets/grafana/comptes

echec() { echo "ECHEC : $*" >&2; exit 1; }

conteneur=${GRAFANA_CONTENEUR:-$(docker ps -q --filter label=com.docker.compose.service=grafana)}
[ -n "$conteneur" ] || echec "Grafana ne tourne pas sur cette machine"
[ "$(echo "$conteneur" | wc -l)" -eq 1 ] || echec "plusieurs Grafana : GRAFANA_CONTENEUR=<nom du conteneur>"

# api METHODE CHEMIN : corps JSON lu sur l'entree standard. Affiche la reponse, puis le code HTTP
# sur la derniere ligne. Identifiants admin dans un fichier temporaire du conteneur : ni dans
# la ligne de commande, ni dans les variables.
api() {
    docker exec -i "$conteneur" sh -c '
        umask 077; f=$(mktemp)
        printf "user = \"%s:%s\"\n" "${GF_SECURITY_ADMIN_USER:-admin}" "$(cat /run/secrets/grafana_admin_password)" > "$f"
        curl -sS -m 20 -K "$f" -X "$1" -H "Content-Type: application/json" --data-binary @- \
            -w "\n%{http_code}" "http://localhost:3000$2"
        r=$?; rm -f "$f"; exit $r' api "$1" "$2"
}
code() { echo "$1" | tail -n 1; }
# Premier "id" de la reponse : celui du compte
identifiant() { echo "$1" | sed -n 's/^{"id":\([0-9]*\).*/\1/p' | head -n 1; }

r=$(api GET /api/user </dev/null) || echec "Grafana injoignable"
case $(code "$r") in
    200) ;;
    401) echec "compte admin refuse : secrets/grafana_admin_password ne correspond plus (grafana cli admin reset-admin-password)" ;;
    *) echec "reponse inattendue de Grafana ($(code "$r"))" ;;
esac

if [ "${1:-}" = "--desactiver" ]; then
    nom=${2:-}
    echo "$nom" | grep -qxE '[a-z0-9._-]+' || echec "Usage : --desactiver NOM"
    r=$(api GET "/api/users/lookup?loginOrEmail=$nom" </dev/null)
    [ "$(code "$r")" = 200 ] || echec "compte $nom introuvable"
    id=$(identifiant "$r")
    [ "$(code "$(api POST "/api/admin/users/$id/disable" </dev/null)")" = 200 ] || echec "desactivation de $nom refusee"
    api POST "/api/admin/users/$id/logout" </dev/null >/dev/null
    echo "  ok    $nom desactive, sessions fermees. Le retirer aussi de $liste"
    exit 0
fi
[ $# -eq 0 ] || echec "option inconnue : $1"

command -v openssl >/dev/null 2>&1 || echec "openssl introuvable"
mkdir -p "$dossier"
attendus=" admin "
# shellcheck disable=SC2034 # reste : colonnes en trop ignorees
grep -vE '^[[:space:]]*(#|$)' "$liste" | tr -d '\r' | while read -r nom role reste; do
    echo "$nom" | grep -qxE '[a-z0-9._-]+' || echec "$liste : identifiant invalide \"$nom\""
    case $role in Admin|Editor|Viewer) ;; *) echec "$liste : role invalide \"$role\" pour $nom" ;; esac
    r=$(api GET "/api/users/lookup?loginOrEmail=$nom" </dev/null)
    case $(code "$r") in
        200) etat="existe deja" ;;
        404)
            # Fichier ecrit AVANT la creation : relance apres un echec = meme mot de passe.
            # Politique de Grafana : majuscule, minuscule, chiffre et symbole garantis.
            [ -s "$dossier/$nom" ] || printf '%s-Aa1' "$(openssl rand -base64 24 | tr -d '\r\n=')" > "$dossier/$nom"
            r=$(printf '{"name":"%s","login":"%s","password":"%s","OrgId":1}' "$nom" "$nom" "$(cat "$dossier/$nom")" \
                | api POST /api/admin/users)
            [ "$(code "$r")" = 200 ] || echec "creation de $nom refusee ($(code "$r")) : $(echo "$r" | sed '$d' | cut -c1-200)"
            r=$(api GET "/api/users/lookup?loginOrEmail=$nom" </dev/null)
            etat="cree, mot de passe dans $dossier/$nom"
            ;;
        *) echec "recherche de $nom : reponse $(code "$r")" ;;
    esac
    id=$(identifiant "$r")
    [ -n "$id" ] || echec "identifiant de $nom introuvable"
    r=$(printf '{"role":"%s"}' "$role" | api PATCH "/api/org/users/$id")
    [ "$(code "$r")" = 200 ] || echec "role de $nom refuse ($(code "$r"))"
    echo "  ok    $nom ($role) : $etat"
done

# Comptes presents dans Grafana mais absents de la liste : signales, jamais supprimes
for nom in $(grep -vE '^[[:space:]]*(#|$)' "$liste" | tr -d '\r' | awk '{ print $1 }'); do attendus="$attendus$nom "; done
r=$(api GET "/api/users?perpage=1000" </dev/null)
for nom in $(echo "$r" | sed '$d' | tr '}' '\n' | grep -v '"isDisabled":true' | grep -o '"login":"[^"]*"' | cut -d'"' -f4); do
    case $attendus in *" $nom "*) ;; *) echo "  ATTENTION  compte hors liste : $nom (sh scripts/grafana-comptes.sh --desactiver $nom)" ;; esac
done
