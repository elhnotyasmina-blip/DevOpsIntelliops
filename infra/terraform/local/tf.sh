#!/usr/bin/env bash
# Lanceur unique pour Terraform (local).
# Garantit : -parallelism=1 (non contournable), mot de passe vmrest jamais dans l'historique,
# application du plan relu, et suppression du fichier de plan (il contient des valeurs en clair).
set -euo pipefail
cd "$(dirname "$0")"

PLAN="local.tfplan" # ignore par Git (*.tfplan), supprime apres usage

need_password() {
  # Garde la variable d'environnement si elle existe, sinon saisie masquee.
  if [[ -z "${TF_VAR_vmrest_password:-}" ]]; then
    read -rsp "Mot de passe vmrest : " TF_VAR_vmrest_password
    echo >&2
    if [[ -z "$TF_VAR_vmrest_password" ]]; then
      echo "Erreur : mot de passe vide." >&2
      exit 1
    fi
  fi
  export TF_VAR_vmrest_password
}

refuse_parallelism() {
  # -parallelism=1 est impose (vmrest ne gere pas les appels simultanes, piege P12).
  local arg
  for arg in "$@"; do
    if [[ "$arg" == -parallelism* ]]; then
      echo "Erreur : -parallelism est impose a 1 par tf.sh, ne le passe pas." >&2
      exit 1
    fi
  done
}

commande="${1:-}"
if [[ $# -gt 0 ]]; then
  shift
fi

case "$commande" in
  init)
    terraform init "$@"
    ;;
  validate)
    terraform fmt -check -recursive
    terraform validate
    ;;
  plan)
    refuse_parallelism "$@"
    need_password
    rm -f "$PLAN" # un plan qui echoue ne doit laisser aucun plan applicable
    if ! terraform plan "$@" -parallelism=1 -out="$PLAN"; then
      rm -f "$PLAN"
      echo "Erreur : plan en echec, aucun plan enregistre." >&2
      exit 1
    fi
    echo "Plan enregistre dans $PLAN. Relis-le, puis : ./tf.sh apply" >&2
    ;;
  apply)
    if [[ $# -gt 0 ]]; then
      echo "Erreur : apply n'accepte pas d'option, il applique le plan relu ($PLAN)." >&2
      exit 1
    fi
    if [[ ! -f "$PLAN" ]]; then
      echo "Erreur : aucun plan ($PLAN). Lance d'abord ./tf.sh plan, relis-le, puis ./tf.sh apply." >&2
      exit 1
    fi
    # Le plan enregistre contient deja les valeurs des variables : pas de mot de passe ici.
    trap 'rm -f "$PLAN"' EXIT # supprime le plan, que l'apply reussisse ou echoue
    terraform apply -parallelism=1 "$PLAN"
    ;;
  destroy)
    refuse_parallelism "$@"
    need_password
    terraform destroy "$@" -parallelism=1
    ;;
  output)
    terraform output -json "${1:-inventory}"
    ;;
  *)
    echo "Usage : ./tf.sh {init|validate|plan|apply|destroy|output [inventory|ansible_inventory]}" >&2
    exit 2
    ;;
esac
