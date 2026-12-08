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

## Après l'apply : allumer les VM et relever leur IP DHCP

Le provider crée les VM **éteintes** et ne sait pas les allumer (aucun attribut d'alimentation, voir la fiche des pièges, règle 6 et T7). Avant le bootstrap Ansible, sur le **PC hôte Windows** :

1. **Allumer** les 4 VM : dans Workstation, ou en ligne de commande (`vmrun` est installé avec Workstation) :
   ```powershell
   vmrun -T ws start "C:\...\Virtual Machines\vm-app\vm-app.vmx" nogui
   ```
2. **Relever l'IP DHCP** de chaque VM (nécessite `open-vm-tools` dans la VM modèle) :
   ```powershell
   vmrun -T ws getGuestIPAddress "C:\...\Virtual Machines\vm-app\vm-app.vmx" -wait
   ```
3. Reporter ces IP dans `ansible/inventories/bootstrap/hosts.yml` (modèle : `ansible/exemples/hosts.bootstrap.example.yml`), puis suivre `docs/ANSIBLE.md`.

Ces deux commandes sont **à valider au test T9**. Si l'API vmrest permet aussi d'allumer et de lire l'IP (endpoints à vérifier dans sa documentation), cette étape pourra être automatisée depuis la VM de contrôle.

## Détruire puis recréer

Les VM gardent des **noms fixes** (`vm-app`, `vm-data`…), car Ansible s'en sert (groupes, `/etc/hosts`). Contrepartie : après un `./tf.sh destroy`, vmrest peut garder une **entrée fantôme**, et le nouvel `apply` échoue avec « The virtual machine already exists » (pièges P7 et P14).

1. `./tf.sh destroy`
2. **Redémarrer vmrest** sur le PC hôte, puis recréer le portproxy (dans cet ordre, piège P5).
3. Vérifier que la liste est propre : `curl -u UTILISATEUR http://IP_HOTE_VMNET8:8697/api/vms`.
4. `./tf.sh plan`, puis `./tf.sh apply`.

## Règles

- Provider `elsudano/vmworkstation` figé à **1.0.4** ; `.terraform.lock.hcl` versionné.
- Toujours `-parallelism=1` (déjà dans `tf.sh`).
- Aucun secret dans Git : `terraform.tfvars`, `*.tfvars.json`, `*.tfplan` et `*.tfstate` sont ignorés.
- Environnements : `staging` et `prod` (mêmes noms que `k8s/overlays/`).
- En cas d'erreur : consulter `docs/PIEGES_TERRAFORM_VMWARE.md` avant de chercher ailleurs.
