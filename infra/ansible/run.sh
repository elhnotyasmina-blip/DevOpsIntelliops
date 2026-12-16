#!/usr/bin/env bash
# Lanceur unique pour Ansible (meme principe que terraform/local/tf.sh).
#   ./run.sh collections                       installe les collections epinglees
#   ./run.sh inventaire                        genere inventories/local/hosts.json depuis Terraform
#   ./run.sh {check|apply} bootstrap           apres le clonage (inventaire des IP DHCP)
#   ./run.sh {check|apply} machines            couche machines : une fois par VM
#   ./run.sh {check|apply} {staging|prod}      couche environnement : deploiement
#   ./run.sh verify {staging|prod}             tests de fumee
# check = --check --diff (rien n'est modifie) ; apply = --diff.
# Options en plus : passees a ansible-playbook (ex. ./run.sh apply machines --skip-tags mises_a_jour).
set -euo pipefail
cd "$(dirname "$0")"

usage() {
  sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//' >&2
  exit 2
}

verifier_coffre() {
  # Refuse un coffre absent ou en clair : un vault.yml non chiffre ne doit jamais partir dans Git.
  local coffre="inventories/$1/group_vars/all/vault.yml"
  if [[ ! -f "$coffre" ]]; then
    echo "Erreur : $coffre absent. Cree-le : ansible-vault create --vault-id $1@prompt $coffre" >&2
    echo "(modele des cles : exemples/vault.example.yml)" >&2
    exit 1
  fi
  if ! head -n 1 "$coffre" | grep -q '^[$]ANSIBLE_VAULT;'; then
    echo "Erreur : $coffre n'est pas chiffre. Chiffre-le : ansible-vault encrypt --vault-id $1@prompt $coffre" >&2
    exit 1
  fi
}

action="${1:-}"
cible="${2:-}"
# Le reste des arguments ("$@") est transmis tel quel a ansible-playbook.
shift $(($# < 2 ? $# : 2))

case "$action" in
  collections)
    ansible-galaxy collection install -r requirements.yml -p collections
    exit 0
    ;;
  inventaire)
    # Fichier temporaire : un echec de Terraform ne doit pas vider l'inventaire existant.
    temporaire="$(mktemp)"
    trap 'rm -f "$temporaire"' EXIT
    ../terraform/local/tf.sh output ansible_inventory > "$temporaire"
    mv "$temporaire" inventories/local/hosts.json
    echo "inventories/local/hosts.json genere (ignore par Git)." >&2
    exit 0
    ;;
  check) mode=(--check --diff) ;;
  apply) mode=(--diff) ;;
  verify) mode=() ;;
  *) usage ;;
esac

case "$action:$cible" in
  verify:staging | verify:prod)
    verifier_coffre "$cible"
    ansible-playbook -i inventories/local -i "inventories/$cible" \
      --vault-id "$cible@prompt" "$@" playbooks/verify.yml
    ;;
  check:bootstrap | apply:bootstrap)
    if [[ ! -f inventories/bootstrap/hosts.yml ]]; then
      echo "Erreur : inventories/bootstrap/hosts.yml absent (modele : exemples/hosts.bootstrap.example.yml, IP DHCP du test T9)." >&2
      exit 1
    fi
    # Premiere connexion aux clones : on accepte une cle INCONNUE, jamais une cle CHANGEE.
    ansible-playbook -i inventories/bootstrap "${mode[@]}" \
      --ssh-common-args='-o StrictHostKeyChecking=accept-new' "$@" playbooks/bootstrap.yml
    ;;
  check:machines | apply:machines)
    ansible-playbook -i inventories/local "${mode[@]}" "$@" playbooks/machines.yml
    ;;
  check:staging | apply:staging | check:prod | apply:prod)
    verifier_coffre "$cible"
    ansible-playbook -i inventories/local -i "inventories/$cible" "${mode[@]}" \
      --vault-id "$cible@prompt" "$@" playbooks/deploy.yml
    ;;
  *) usage ;;
esac
