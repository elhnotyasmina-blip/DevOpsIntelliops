#!/bin/sh
# =============================================================================
# Certificats du portier HTTPS SANS nom de domaine public (tests, reseau interne) :
# notre propre autorite de certification, puis un certificat signe par elle.
#
#   sh scripts/edge-certificat.sh <dossier> <nom> <domaine> [domaine...]
#     cree <dossier>/<nom>.crt et <nom>.key pour ces domaines (nom : prod ou staging)
#     et, au premier appel, l'autorite : <dossier>/autorite/autorite.crt et autorite.key
#
# Exemple : sh scripts/edge-certificat.sh secrets/edge prod app.intelliops.test hooks.intelliops.test
#
# Le navigateur fait confiance apres installation de autorite.crt (PAS la cle) sur chaque poste.
# autorite.key signe n'importe quel certificat : la garder HORS du serveur, comme un coffre.
# Production avec un vrai domaine : EDGE_CERTIFICATS=acme (Let's Encrypt), pas ce script.
# Aucune cle n'est affichee. Refuse d'ecraser un certificat existant.
# =============================================================================
set -eu
umask 077
# Git Bash (Windows) : ne pas transformer "/CN=..." en chemin, mais garder la conversion des chemins
unset MSYS_NO_PATHCONV
export MSYS2_ARG_CONV_EXCL="/CN="
ssl_echec() { echo "openssl : echec ($1)" >&2; exit 1; }

[ $# -ge 3 ] || { echo "Usage : sh scripts/edge-certificat.sh <dossier> <prod|staging> <domaine> [domaine...]" >&2; exit 1; }
dossier=$1; nom=$2; shift 2
case $nom in prod|staging) ;; *) echo "nom : prod ou staging" >&2; exit 1 ;; esac
for d in "$@"; do
    echo "$d" | grep -qxE '[a-z0-9]([a-z0-9.-]*[a-z0-9])?' || { echo "domaine invalide : $d" >&2; exit 1; }
done
command -v openssl >/dev/null 2>&1 || { echo "openssl introuvable" >&2; exit 1; }
[ -e "$dossier/$nom.crt" ] && { echo "$dossier/$nom.crt existe deja : rien n'est modifie" >&2; exit 1; }
mkdir -p "$dossier/autorite"

# Autorite : 10 ans, ne sert qu'a signer
if [ ! -s "$dossier/autorite/autorite.key" ]; then
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
        -subj "/CN=IntelliOps autorite de test" \
        -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
        -addext "keyUsage=critical,keyCertSign,cRLSign" \
        -keyout "$dossier/autorite/autorite.key" -out "$dossier/autorite/autorite.crt" 2>/dev/null \
        || ssl_echec "autorite"
fi

# Certificat du site : 825 jours (limite des navigateurs), domaines dans subjectAltName
san=""
for d in "$@"; do san="${san:+$san,}DNS:$d"; done
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj "/CN=$1" \
    -keyout "$dossier/$nom.key" -out "$dossier/$nom.csr" 2>/dev/null || ssl_echec "cle du site"
printf 'basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=%s\n' "$san" > "$dossier/$nom.ext"
openssl x509 -req -in "$dossier/$nom.csr" -CA "$dossier/autorite/autorite.crt" -CAkey "$dossier/autorite/autorite.key" \
    -CAcreateserial -days 825 -extfile "$dossier/$nom.ext" -out "$dossier/$nom.crt" 2>/dev/null || ssl_echec "signature"
rm -f "$dossier/$nom.csr" "$dossier/$nom.ext" "$dossier/autorite/autorite.srl"
echo "Cree : $dossier/$nom.crt et $nom.key ($*). Autorite a installer sur les postes : $dossier/autorite/autorite.crt"
