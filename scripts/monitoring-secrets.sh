#!/bin/sh
# =============================================================================
# Secrets entre les collecteurs et la reception (production sur plusieurs VM) :
#
#   sh scripts/monitoring-secrets.sh [--renouveler] [dossier]      (defaut : secrets/)
#
#   collecteur/password      mot de passe d'envoi des mesures   vm-app, vm-data, vm-llm
#   reception/reception.crt  certificat HTTPS (non secret)      les 4 VM
#   reception/reception.key  cle privee du certificat           vm-monitoring SEULEMENT
#   reception/htpasswd       empreinte du mot de passe          vm-monitoring SEULEMENT
#
# Rien n'est affiche. Refuse d'ecraser des secrets existants sans --renouveler.
# Apres un renouvellement : redeployer les 4 VM (les anciens collecteurs sont refuses).
# =============================================================================
set -eu
umask 077

renouveler=non
if [ "${1:-}" = "--renouveler" ]; then renouveler=oui; shift; fi
dossier="${1:-$(cd "$(dirname "$0")/.." && pwd)/secrets}"
jours=825

command -v openssl >/dev/null 2>&1 || { echo "openssl introuvable" >&2; exit 1; }
if [ "$renouveler" = non ]; then
    for f in collecteur/password reception/reception.crt reception/reception.key reception/htpasswd; do
        if [ -e "$dossier/$f" ]; then
            echo "$dossier/$f existe deja : rien n'est modifie (--renouveler pour remplacer)" >&2
            exit 1
        fi
    done
fi
mkdir -p "$dossier/collecteur" "$dossier/reception"
cd "$dossier"

# Certificat autosigne, connu d'avance par les collecteurs : aucune autorite a proteger.
# "reception" est le nom utilise par les collecteurs, quelle que soit l'IP de la VM.
# (MSYS_NO_PATHCONV : sous Git Bash, "/CN=..." serait pris pour un chemin)
if ! erreur=$(MSYS_NO_PATHCONV=1 openssl req -x509 -newkey rsa:3072 -sha256 -nodes -days "$jours" \
    -subj "/CN=reception" -addext "subjectAltName=DNS:reception" \
    -keyout reception/reception.key -out reception/reception.crt 2>&1); then
    echo "Certificat non cree : $erreur" >&2
    exit 1
fi
# Certificat public : lu par la reception et par les collecteurs (utilisateurs differents)
chmod 644 reception/reception.crt

openssl rand -hex 32 | tr -d '\r\n' > collecteur/password
# Mot de passe lu sur l'entree standard : jamais visible dans la liste des processus
empreinte=$(openssl passwd -6 -stdin < collecteur/password | tr -d '\r\n')
printf 'collecteur:%s\n' "$empreinte" > reception/htpasswd

echo "Secrets crees dans $dossier (certificat valable $jours jours). Proprietaires : secrets/README.md"
