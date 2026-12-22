#!/bin/sh
# =============================================================================
# Secrets entre les collecteurs et la reception (production et staging sur plusieurs VM) :
#
#   sh scripts/monitoring-secrets.sh [dossier]                       cree tout (defaut : secrets/)
#   sh scripts/monitoring-secrets.sh --renouveler QUOI [dossier]     QUOI : prod, staging,
#                                                                    certificat ou tout
#
#   collecteur/password-prod     envoi des mesures de prod       vm-app, vm-data, vm-llm
#   collecteur/password-staging  envoi des mesures de staging    vm-app, vm-data (projet staging)
#   reception/reception.crt      certificat HTTPS (non secret)   les 4 VM
#   reception/reception.key      cle privee du certificat        vm-monitoring SEULEMENT
#   reception/htpasswd           empreintes des mots de passe    vm-monitoring SEULEMENT
#
# Rien n'est affiche. Refuse d'ecraser des secrets existants sans --renouveler.
# Apres un renouvellement, deposer les nouveaux fichiers puis RECREER les conteneurs concernes :
#   prod, staging : reception, puis les collecteurs de cet environnement
#   certificat    : reception, puis tous les collecteurs
# =============================================================================
set -eu
umask 077

quoi=creer
if [ "${1:-}" = "--renouveler" ]; then
    quoi="${2:-}"
    case "$quoi" in
        prod|staging|certificat|tout) shift 2 ;;
        *) echo "Usage : --renouveler prod|staging|certificat|tout [dossier]" >&2; exit 1 ;;
    esac
fi
case "${1:-}" in -*) echo "Option inconnue : $1" >&2; exit 1 ;; esac
dossier="${1:-$(cd "$(dirname "$0")/.." && pwd)/secrets}"
jours=825

command -v openssl >/dev/null 2>&1 || { echo "openssl introuvable" >&2; exit 1; }
fichiers="collecteur/password-prod collecteur/password-staging reception/reception.crt reception/reception.key reception/htpasswd"
for f in $fichiers; do
    if [ "$quoi" = creer ] && [ -e "$dossier/$f" ]; then
        echo "$dossier/$f existe deja : rien n'est modifie (--renouveler pour remplacer)" >&2
        exit 1
    fi
    # Renouveler une partie suppose que le reste existe (sinon htpasswd serait incomplet)
    if [ "$quoi" != creer ] && [ "$quoi" != tout ] && [ ! -s "$dossier/$f" ]; then
        echo "$dossier/$f absent : lancer d'abord le script sans option, ou --renouveler tout" >&2
        exit 1
    fi
done
mkdir -p "$dossier/collecteur" "$dossier/reception"
cd "$dossier"

# Certificat autosigne, connu d'avance par les collecteurs : aucune autorite a proteger.
# "reception" est le nom utilise par les collecteurs, quelle que soit l'IP de la VM.
# (MSYS_NO_PATHCONV : sous Git Bash, "/CN=..." serait pris pour un chemin)
certificat() {
    if ! erreur=$(MSYS_NO_PATHCONV=1 openssl req -x509 -newkey rsa:3072 -sha256 -nodes -days "$jours" \
        -subj "/CN=reception" -addext "subjectAltName=DNS:reception" \
        -keyout reception/reception.key.nouveau -out reception/reception.crt.nouveau 2>&1); then
        rm -f reception/reception.key.nouveau reception/reception.crt.nouveau
        echo "Certificat non cree : $erreur" >&2
        exit 1
    fi
    # Certificat public : lu par la reception et par les collecteurs (utilisateurs differents)
    chmod 644 reception/reception.crt.nouveau
    mv -f reception/reception.key.nouveau reception/reception.key
    mv -f reception/reception.crt.nouveau reception/reception.crt
}

# Un mot de passe par environnement : si celui de staging fuit, la production ne change rien
mot_de_passe() {
    openssl rand -hex 32 | tr -d '\r\n' > "collecteur/password-$1.nouveau"
    mv -f "collecteur/password-$1.nouveau" "collecteur/password-$1"
}

# Empreintes recalculees depuis les deux fichiers : toujours coherentes avec eux
empreintes() {
    for e in prod staging; do
        # Mot de passe lu sur l'entree standard : jamais visible dans la liste des processus
        empreinte=$(openssl passwd -6 -stdin < "collecteur/password-$e" | tr -d '\r\n')
        [ -n "$empreinte" ] || { echo "Empreinte non calculee ($e)" >&2; exit 1; }
        printf '%s:%s\n' "$e" "$empreinte"
    done > reception/htpasswd.nouveau
    mv -f reception/htpasswd.nouveau reception/htpasswd
}

case "$quoi" in
    creer|tout) certificat; mot_de_passe prod; mot_de_passe staging; empreintes ;;
    certificat) certificat ;;
    prod|staging) mot_de_passe "$quoi"; empreintes ;;
esac

echo "Secrets a jour dans $dossier ($quoi ; certificat valable $jours jours apres sa creation)."
echo "Proprietaires et VM : secrets/README.md"
