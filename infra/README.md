# infra/ : infrastructure IntelliOps

Infrastructure en deux outils : **Terraform** crée les VM, **Ansible** les configure.
Même architecture logique (4 VM : app, data, monitoring, llm) en local (VMware Workstation) et sur AWS.

## Contenu

| Dossier | Rôle | État |
|---|---|---|
| `terraform/local/` | Crée les 4 VM sur VMware Workstation via vmrest | en cours |
| `terraform/aws/` | Même contrat de sortie, autre fournisseur | à venir |
| `ansible/` | Couche machines (`bootstrap`, `base`, `docker`) et couche environnement (`deploy`, `staging` et `prod`) : voir `docs/ANSIBLE.md` | écrit, non exécuté |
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

./tf.sh init
./tf.sh validate
./tf.sh plan                                   # demande le mot de passe vmrest (saisie masquée)
./tf.sh apply                                  # applique exactement le plan relu
./tf.sh output                                 # contrat commun (inventory)
./tf.sh output ansible_inventory > inventaire.json
```

**Mot de passe vmrest.** `tf.sh` le demande en **saisie masquée** : il n'apparaît ni à l'écran ni dans l'historique du shell. Ne pas écrire `export TF_VAR_vmrest_password='...'` dans le terminal (la commande resterait dans `~/.bash_history`). Si la variable existe déjà dans l'environnement, `tf.sh` l'utilise.

**Plan puis apply.** `./tf.sh plan` enregistre le plan dans `local.tfplan` ; `./tf.sh apply` applique ce fichier, puis le supprime (même en cas d'échec), car il contient les valeurs des variables en clair. `-parallelism=1` est imposé et ne peut pas être remplacé.

**Fichier de verrouillage.** `.terraform.lock.hcl` est versionné : il enregistre les empreintes du provider (Linux et Windows) et `terraform init` refuse un paquet différent. Il protège les téléchargements suivants, pas le premier. Pour le régénérer après un changement de version voulu :

```bash
terraform providers lock -platform=linux_amd64 -platform=windows_amd64
```

## Règles

- Provider `elsudano/vmworkstation` figé à **1.0.4** ; `.terraform.lock.hcl` versionné.
- Toujours `-parallelism=1` (déjà dans `tf.sh`).
- Aucun secret dans Git : `terraform.tfvars`, `*.tfvars.json`, `*.tfplan` et `*.tfstate` sont ignorés.
- Environnements : `staging` et `prod` (mêmes noms que `k8s/overlays/`).
- En cas d'erreur : consulter `docs/PIEGES_TERRAFORM_VMWARE.md` avant de chercher ailleurs.
