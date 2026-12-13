# Pièges connus : Terraform + VMware Workstation (provider elsudano/vmworkstation)

Fiche de référence de l'équipe. À lire AVANT d'écrire ou de lancer du Terraform sur VMware.

## Sources et niveau de confiance

| Sigle | Signification |
|---|---|
| ✅ | Vécu et résolu sur notre propre infrastructure (projet Trusty, mai 2026) |
| 📖 | Rapporté dans un article d'un autre auteur (6 mai 2026), non testé par nous |
| ❓ | Hypothèse à tester dans le test préalable (section 4) |

Environnement de référence : VMware Workstation 17 Pro (vmrest 1.3.1 observé), Ubuntu 22.04 pour la VM de contrôle, Terraform 1.15.2, provider `elsudano/vmworkstation` **1.0.4**.
Le provider est maintenu par la communauté (ni VMware ni HashiCorp).

## 1. Règles d'or

1. **Provider figé à `1.0.4`.** Les versions 2.0.0 et 2.0.1 plantent (piège P1). Ne jamais mettre `~>` ni « latest » sur ce provider. Versionner `.terraform.lock.hcl`.
2. **Toujours `-parallelism=1`** : vmrest ne gère pas les appels simultanés.
3. **La VM modèle est une VM séparée, éteinte, jamais la VM de contrôle.**
4. **Démarrer vmrest AVANT le portproxy Windows.**
5. **Aucun identifiant dans le code ni dans Git** (variables d'environnement `TF_VAR_...`, ou `terraform.tfvars` ignoré par Git).
6. **Les VM clonées restent éteintes** : Terraform crée la VM, il ne l'allume pas. Le cycle réel est : Terraform crée (éteinte) → allumer → découvrir l'IP → bootstrap Ansible (IP statique) → configuration (test T9).
7. **Le disque vient du modèle** : la ressource n'a pas d'attribut de taille de disque. Prévoir **40 Go** pour le disque de la VM modèle (images Docker, modèles Ollama).

## 2. Tableau des pièges

| # | Symptôme (message exact) | Cause | Correctif | Source |
|---|---|---|---|---|
| P1 | `panic: runtime error: index out of range [0] with length 0` puis `The terraform-provider-vmworkstation_v2.0.0 plugin crashed!` (trace sur `wsapiclient.go:197`, `CreateVM`) | Bug du provider en version 2.0.x : il lit les cartes réseau de la VM modèle et plante quand la liste est vide | Figer le provider à `1.0.4` dans `required_providers`, puis `terraform init -upgrade` | ✅ 📖 |
| P2 | `StatusCode:404 Resource Not Found, the VmWare API isn't working properly` | L'URL du provider n'a pas le suffixe `/api` (le provider appelle `/vms` au lieu de `/api/vms`) | Terminer l'URL par `/api` : `http://IP_HOTE_VMNET8:8697/api` | ✅ 📖 |
| P3 | `StatusCode:409, Code Error:107, Message:The virtual machine is not powered off` | La VM source du clonage est allumée (ex. on a cloné la VM de contrôle elle-même) | Créer une VM modèle séparée et l'éteindre. vmrest ne peut pas cloner une VM allumée | ✅ 📖 |
| P4 | `StatusCode:400, Code Error:121, Message:Redundant parameter: vmnet1 (ou vmnet8) for this operation` | Observé en 2.0.0 avec une VM modèle ayant une ou plusieurs cartes réseau | Contournement utilisé : VM modèle sans carte réseau. **À retester avec 1.0.4 : voir section 4, test T5** | ✅ (2.0.0) ❓ (1.0.4) |
| P5 | `curl: (56) Recv failure: Connection was reset` ou `curl: (52) Empty reply from server` | vmrest arrêté ou dans un état incohérent, ou portproxy créé dans le mauvais ordre | Arrêter le portproxy, relancer vmrest, tester sur `127.0.0.1:8697`, puis recréer le portproxy | ✅ 📖 |
| P6 | `{"Code":1,"Message":"Authentication failed"}` avec curl sans identifiants | Normal : vmrest répond, il attend simplement les identifiants | Rien à corriger : c'est la preuve que la connexion fonctionne | ✅ 📖 |
| P7 | `StatusCode:409, Code Error:108, Message:The virtual machine already exists` | Reste d'une tentative échouée : dossier de VM déjà créé, ou entrée fantôme dans vmrest | Lister avec `GET /api/vms`, supprimer les dossiers de VM créés, nettoyer l'état Terraform (`terraform destroy`), relancer. Si une entrée fantôme persiste : redémarrer vmrest | ✅ 📖 |
| P8 | `terraform init` : `Failed to query available provider packages ... lookup registry.terraform.io ... i/o timeout` | La VM de contrôle n'a plus Internet : le service « VMware NAT Service » de Windows s'est arrêté | PowerShell admin : `Start-Service -Name "VMware NAT Service"`, puis `ping 8.8.8.8` depuis la VM de contrôle | ✅ |
| P9 | `Unsupported argument: An argument named "username" is not expected here` (idem `endpoint`) | Les noms d'arguments diffèrent entre 2.x et 1.0.4 | En 1.0.4 : `user` et `url` (au lieu de `username` et `endpoint`) | ✅ 📖 |
| P10 | `The provider elsudano/vmworkstation does not support resource type "vmworkstation_virtual_machine"` | Le type de ressource diffère en 1.0.4 | Utiliser `vmworkstation_vm` (dans `main.tf` et `outputs.tf`). Vérifier avec `terraform providers schema -json` | ✅ 📖 |
| P11 | `One of the parameters was invalid: path` | Le `path` n'est pas le chemin complet du fichier `.vmx`, ou ne correspond pas à l'emplacement réel des VM de Workstation | Chemin complet avec le fichier `.vmx` et antislashs doublés, ex. `C:\\Users\\<utilisateur>\\Documents\\Virtual Machines\\VM-X\\VM-X.vmx`. L'emplacement se vérifie dans Workstation > Edit > Preferences > Workspace. Mettre le chemin dans une variable | ✅ 📖 |
| P12 | Erreurs aléatoires quand plusieurs VM sont créées en même temps | vmrest ne gère pas les appels concurrents | Toujours `terraform apply -parallelism=1` | ✅ 📖 |
| P13 | Après un redémarrage de Windows, la VM de contrôle n'atteint plus vmrest | Le portproxy `netsh` ne survit pas au redémarrage | Le recréer à chaque démarrage (idéalement un script de démarrage), en lançant vmrest d'abord | 📖 |
| P14 | `terraform destroy` terminé mais une VM fantôme reste listée dans vmrest | vmrest garde une entrée après la suppression | Redémarrer vmrest | 📖 |
| P15 | `Your version of Terraform is out of date!` | Message informatif | Sans danger : on fige volontairement la version | ✅ |
| P16 | La VM modèle ne démarre pas, sans message clair | Image `aarch64` (ARM) téléchargée au lieu de `amd64` | Toujours `amd64` sur un PC Intel/AMD | 📖 |

## 3. Séquence de diagnostic (dans cet ordre)

1. **Windows, vmrest seul** : `curl.exe -u UTILISATEUR http://127.0.0.1:8697/api/vms` doit renvoyer la liste des VM (JSON).
2. **Windows, via l'IP VMnet8** : même commande avec `IP_HOTE_VMNET8`.
3. **Depuis la VM de contrôle** : `curl -u UTILISATEUR http://IP_HOTE_VMNET8:8697/api/vms`.
4. **Internet depuis la VM de contrôle** : `ping 8.8.8.8` (sinon P8).
5. `terraform init`, puis `terraform validate`, puis `terraform plan`, puis `terraform apply -parallelism=1`.
6. **Journaux détaillés** en cas d'erreur :
   ```bash
   export TF_LOG=TRACE
   export TF_LOG_PATH="/tmp/terraform-trace.log"   # hors du dépôt
   ./tf.sh plan
   grep -n "panic" /tmp/terraform-trace.log
   rm -f /tmp/terraform-trace.log
   unset TF_LOG TF_LOG_PATH
   ```
   **Ne jamais partager un journal TRACE** (ni dans un ticket, ni dans une discussion, ni à une IA) : il contient l'identifiant et le mot de passe vmrest en clair (lignes « Input values », observé sur Trusty). Recopier seulement les lignes d'erreur, après relecture.
7. **Connaître les arguments exacts d'un provider** : `terraform providers schema -json | python3 -m json.tool`.

**Remarque sur l'IP à utiliser.** Utiliser l'adresse de la carte « VMware Network Adapter VMnet8 » de Windows (`ipconfig`), comme dans la configuration qui a fonctionné. Ne pas se fier au seul résultat de `ip route` dans la VM : sur un réseau NAT VMware, la passerelle par défaut est généralement le routeur virtuel et non l'hôte (hypothèse, à confirmer au premier test).

## 4. Test préalable (avant tout vrai code, environ 15 minutes)

Projet jetable de 2 VM, avec le provider `1.0.4` figé. Chaque test a un résultat attendu et un résultat réel à noter.

| Test | Question | Résultat |
|---|---|---|
| T1 | `curl` Windows local, puis via IP VMnet8, puis depuis la VM de contrôle : réponse JSON ? | à noter |
| T2 | `terraform init` fonctionne avec Internet depuis la VM de contrôle ? | à noter |
| T3 | Une seule VM clonée avec `apply -parallelism=1` : création réussie ? | à noter |
| T4 | Deux VM avec `for_each` sur une table de VM : création réussie ? | à noter |
| T5 | **VM modèle AVEC une carte réseau** : le clonage réussit-il en 1.0.4 ? Si oui, les clones héritent-ils de la carte ? (supprimerait l'étape manuelle d'ajout de carte réseau) | à noter |
| T6 | `terraform destroy` puis relance : pas d'erreur « already exists » ? | à noter |
| T7 | Le provider expose-t-il l'adresse IP d'une VM allumée ? | **Confirmé par le schéma (`terraform providers schema -json`) : ni IP ni état d'alimentation.** `vmworkstation_vm` n'a que `denomination`, `description`, `memory`, `path`, `processors`, `sourceid` et `id`. L'IP du contrat de sortie est donc l'IP prévue (table `vms`) |
| T8 | Deux clones allumés ont-ils des `machine-id`, des clés d'hôte SSH et des **IP DHCP différents** ? (le modèle doit avoir été éteint après `sudo truncate -s 0 /etc/machine-id`) | à noter |
| T9 | **Allumage et découverte d'IP** sans étape manuelle : par l'API vmrest ou par `vmrun` (`vmrun -T ws getGuestIPAddress "<chemin.vmx>" -wait`) ; nécessite `open-vm-tools` dans le modèle. Endpoints exacts à vérifier dans la documentation de vmrest | à noter |

**Clés d'hôte SSH.** Le modèle garde ses clés d'hôte (sinon `ssh.service` peut refuser de démarrer) ; le rôle `bootstrap` les régénère sur chaque clone. **Le rôle `bootstrap` doit exécuter `ssh-keygen -R <ip>` après la régénération des clés d'hôte** (sur la VM de contrôle), puis enregistrer la nouvelle empreinte : sinon SSH refuse la connexion suivante (empreinte changée).

## 5. Points non résolus

- **Lecture des journaux de la version 2.0.0** : des lignes de journal montrent des valeurs par défaut (`localhost`, `Admin`) alors que le fichier du provider contenait d'autres valeurs. Cette interprétation (« le provider ignore la configuration ») n'est pas confirmée : les erreurs 404 puis 409 observées avant montrent que l'API était bien jointe via l'URL configurée. Le blocage réel était le plantage P1. Sans importance tant que le provider reste en 1.0.4.
- **Les versions 2.x sont-elles corrigées ?** L'article de référence indique un bug confirmé sans correctif à la date de rédaction (mai 2026). À vérifier avant toute montée de version, et seulement avec le test préalable ci-dessus.
- **Carte réseau du modèle en 1.0.4** : voir test T5.
- **Allumage des clones et IP statique sans étape manuelle** : voir tests T8 et T9.

## 6. Hygiène

- Ne jamais copier cette fiche avec des identifiants, des captures contenant des mots de passe ou des chemins personnels.
- Les identifiants de l'API vmrest se créent avec `vmrest.exe -C` et restent chez la personne qui possède le PC.
