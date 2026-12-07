# infra/ : infrastructure IntelliOps

Infrastructure en deux outils : **Terraform** crée les VM, **Ansible** les configure.
Même architecture logique (4 VM : app, data, monitoring, llm) en local (VMware Workstation) et sur AWS.

## Contenu

| Dossier | Rôle | État |
|---|---|---|
| `terraform/local/` | Crée les 4 VM sur VMware Workstation via vmrest | en cours |
| `terraform/aws/` | Même contrat de sortie, autre fournisseur | à venir |
| `ansible/` | Rôles par fonction, inventaires staging et production | à venir |
| `docs/` | Fiche des pièges connus Terraform + VMware | à lire avant de commencer |

## Prérequis (une seule fois, sur le PC hôte)

1. VM de contrôle Ubuntu 22.04 avec Terraform 1.15.2 et Ansible 2.17.
2. `vmrest.exe -C` pour créer l'utilisateur de l'API (les identifiants restent chez la personne qui possède le PC).
3. `vmrest.exe` lancé **en premier**, puis le portproxy Windows (voir `docs/PIEGES_TERRAFORM_VMWARE.md`).
4. Une VM modèle **éteinte** : son ID s'obtient avec `curl -u UTILISATEUR http://IP_HOTE_VMNET8:8697/api/vms`.

## Utilisation (depuis la VM de contrôle)

```bash
cd infra/terraform/local
cp terraform.tfvars.example terraform.tfvars   # puis compléter les valeurs
export TF_VAR_vmrest_password='...'            # jamais dans un fichier
chmod +x tf.sh

./tf.sh init
./tf.sh validate
./tf.sh plan
./tf.sh apply
./tf.sh output
```

## Règles

- Provider `elsudano/vmworkstation` figé à **1.0.4** ; `.terraform.lock.hcl` versionné.
- Toujours `-parallelism=1` (déjà dans `tf.sh`).
- Aucun secret dans Git : `terraform.tfvars` et `*.tfstate` sont ignorés.
- En cas d'erreur : consulter `docs/PIEGES_TERRAFORM_VMWARE.md` avant de chercher ailleurs.
