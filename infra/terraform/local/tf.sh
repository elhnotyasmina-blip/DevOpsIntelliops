#!/usr/bin/env bash
# Lanceur unique pour Terraform (local). Garantit -parallelism=1 et la presence du mot de passe.
set -euo pipefail
cd "$(dirname "$0")"

need_password() {
  if [[ -z "${TF_VAR_vmrest_password:-}" ]]; then
    echo "Erreur : exporte d'abord le mot de passe vmrest :" >&2
    echo "  export TF_VAR_vmrest_password='...'" >&2
    exit 1
  fi
}

case "${1:-}" in
  init)
    terraform init
    ;;
  validate)
    terraform fmt -check -recursive
    terraform validate
    ;;
  plan)
    need_password
    terraform plan -parallelism=1
    ;;
  apply)
    need_password
    terraform apply -parallelism=1
    ;;
  destroy)
    need_password
    terraform destroy -parallelism=1
    ;;
  output)
    terraform output -json inventory
    ;;
  *)
    echo "Usage : ./tf.sh {init|validate|plan|apply|destroy|output}" >&2
    exit 2
    ;;
esac
