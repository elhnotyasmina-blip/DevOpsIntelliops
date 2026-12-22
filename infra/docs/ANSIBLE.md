# Ansible : configuration des VM et déploiement (V1, Docker Compose)

Terraform crée les 4 VM (éteintes), Ansible les configure. Tout se lance depuis la VM de contrôle, dans `infra/ansible/`, avec `run.sh`.

## 1. Deux couches

| Couche | Rôle | Combien de fois | Inventaire |
|---|---|---|---|
| **Machines** | `bootstrap` (une fois après le clonage), `base`, `docker` | une fois par VM | `inventories/bootstrap` puis `inventories/local` |
| **Environnement** | `deploy` : projet Compose `intelliops-<env>`, ports, `.env` et secrets | une fois par environnement | `inventories/local` + `inventories/<env>` |

Pourquoi : staging et prod partagent les mêmes VM. Configurer les machines une fois par environnement ferait écraser la configuration de l'un par l'autre (pare-feu, ports).

Services partagés : Ollama (`vm-llm`) et la supervision (`vm-monitoring`) existent en un seul exemplaire (projet `intelliops-partage`), car deux Ollama ne tiennent pas en RAM. Seul le déploiement **prod** les installe ; staging les utilise.

## 2. Ordre d'exécution

```bash
cd infra/ansible
./run.sh collections                 # une fois : collections épinglées dans ./collections
# Clones allumés, IP DHCP découvertes (test T9) -> inventories/bootstrap/hosts.yml
./run.sh check bootstrap && ./run.sh apply bootstrap
./run.sh inventaire                  # inventories/local/hosts.json depuis Terraform
./run.sh check machines && ./run.sh apply machines
./run.sh check prod && ./run.sh apply prod          # prod d'abord : il installe les services partagés
./run.sh verify prod
./run.sh check staging && ./run.sh apply staging
./run.sh verify staging
```

`check` = `--check --diff` : rien n'est modifié. Un premier `check` peut échouer sur des tâches qui dépendent de paquets pas encore installés : c'est normal.

Options en plus : passées telles quelles à `ansible-playbook`. Exemple : `./run.sh apply machines --skip-tags mises_a_jour` (sans les mises à jour de paquets).

**Ordre de déploiement : prod avant staging.** Ollama (`vm-llm`) et la supervision (`vm-monitoring`) sont partagés et seul `apply prod` les installe (`apply staging` les saute). Si staging est déployé en premier sur des VM neuves, ses agents n'ont pas de LLM et rien ne le supervise, jusqu'au premier `apply prod`. Pour la même raison, `verify staging` sur `vm-llm` et `vm-monitoring` échoue tant que prod n'a pas été déployé.

**Critère d'idempotence** : un second `apply` doit finir avec `changed=0`.

## 3. Bootstrap (après le clonage)

- Inventaire séparé (`inventories/bootstrap/hosts.yml`, ignoré par Git, modèle dans `exemples/`) : `ansible_host` = IP DHCP, `bootstrap_ip` = IP prévue.
- Première connexion : `run.sh` accepte une clé d'hôte **inconnue** (`StrictHostKeyChecking=accept-new`), jamais une clé **changée**.
- Le rôle régénère une fois les clés d'hôte SSH (héritées du modèle), puis retire les anciennes empreintes du `known_hosts` de la VM de contrôle (équivalent de `ssh-keygen -R <ip>`, module `known_hosts`), et enregistre la nouvelle empreinte, lue par la connexion déjà ouverte.
- Il écrit l'IP statique (netplan), l'applique en asynchrone (la connexion SSH tombe), attend la VM sur sa nouvelle IP et vérifie l'adresse.
- Prérequis de la VM modèle : `open-vm-tools`, compte `intelliops` avec la clé publique de la VM de contrôle et `sudo` sans mot de passe, `/etc/machine-id` vidé avant l'arrêt (sinon les clones peuvent recevoir la même IP DHCP, test T8).

## 4. Pare-feu

- `ufw` : trafic entrant refusé par défaut ; SSH seulement depuis la VM de contrôle (`base_controle_ip`).
- **Docker contourne `ufw`** pour les ports publiés. Ces ports sont donc filtrés dans la chaîne `DOCKER-USER` (bloc ajouté à `/etc/ufw/after.rules`) : un port n'est joignable que depuis les VM listées dans `base_ports_conteneurs` (`depuis: app`, ou `any` pour le frontend public, en HTTP en attendant Traefik et le TLS).
- Les règles sont générées depuis l'inventaire : `depuis: app` devient une règle par IP des VM du groupe `app`.
- `verify.yml` teste les deux sens : vm-app joint PostgreSQL, vm-monitoring ne le joint pas.
- **Limite connue** : le port 9100 (`base_ports_supervision`) est ouvert depuis vm-monitoring, mais node_exporter n'est **pas encore installé**. Rien n'écoute sur ce port : Prometheus ne collecte pas encore les métriques des machines. Proposition en attente : l'installer sur chaque VM par Ansible (paquet Ubuntu), hors Compose.

## 4 bis. SSH

- Durcissement dans `/etc/ssh/sshd_config.d/00-intelliops.conf` : clé seulement, pas de root, compte `intelliops` seulement.
- Pourquoi `00-` : sshd garde la **première** valeur lue, et lit les fichiers par ordre alphabétique. `50-cloud-init.conf` (présent sur Ubuntu cloud) peut contenir `PasswordAuthentication yes` : notre fichier doit passer avant.
- `verify.yml` le prouve sur la configuration effective (`sshd -T`) : `passwordauthentication no` et `permitrootlogin no`.

## 5. Coffre (ansible-vault)

- Un coffre **par environnement**, avec son propre mot de passe : celui de staging n'ouvre pas les secrets de prod.
- Création : `ansible-vault create --vault-id staging@prompt inventories/staging/group_vars/all/vault.yml` (idem prod). Clés à reprendre de `exemples/vault.example.yml`.
- Indirection : les variables lisibles (`deploy_secrets`) pointent vers `vault_*`. On voit quelles clés existent sans déchiffrer.
- `run.sh` refuse un `vault.yml` absent ou **non chiffré**.
- Sur la VM, les secrets sont dans `/opt/intelliops/<projet>/.env` (droits `0600`, root). Les tâches qui les manipulent sont en `no_log`.

## 6. Décisions

| Décision | Statut |
|---|---|
| V1 : Docker Compose sur chacune des 4 VM ; k3s en V2 (VM 1 et VM 4), VM 2 et VM 3 hors cluster | **Confirmée** (Livrable 1) |
| Deux couches (machines, environnement), bootstrap hors de `machines.yml` | Décidée |
| Un projet Compose par environnement, services partagés (Ollama, supervision) déployés par prod | Décidée, à valider avec l'équipe |
| Noms d'hôte entre VM (`vm-data`, `vm-llm`) dans `/etc/hosts` : pour l'administration de la VM seulement. Un conteneur ne lit pas ce fichier : les adresses du `.env` (`DB_HOST`, `QDRANT_URL`, `LLM_OLLAMA_BASE_URL `) sont des IP, calculées depuis l'inventaire | Décidée |
| Ports hôte : une seule table, `intelliops_ports` (`inventories/local/group_vars/all.yml`). Le pare-feu, le `.env` et `verify.yml` en sont calculés ; `deploy` refuse un port écrit aussi dans `deploy_variables` | Décidée |
| Compose : base + `.prod` + `docker-compose.vm-<role>.yml` (branche `feat/compose-par-vm`), ports liés à l'IP privée (`BIND_IP`) | Décidée |
| Pare-feu : `ufw` pour l'hôte, `DOCKER-USER` pour les conteneurs | Décidée, **à tester** |
| Collections : versions du paquet `ansible` 10.7.0 (ansible-core 2.17) | Décidée |

## 7. Hypothèses (à vérifier sur le PC hôte)

- Nom de la carte réseau : lu sur la VM (route par défaut), pas écrit en dur.
- Passerelle et DNS du NAT VMnet8 (souvent `.2`) : à relever au test.
- Les règles `DOCKER-USER` dans `after.rules` (méthode connue `ufw` + Docker) : à valider par `verify.yml`.
- `-i inventories/local -i inventories/<env>` charge bien les `group_vars` de l'environnement : à confirmer avec `ansible-inventory -i inventories/local -i inventories/staging --host vm-app`.

## 8. Questions ouvertes (réponses attendues de l'équipe)

1. **Découpage Compose** : proposé dans `feat/compose-par-vm` (surcharges par VM, `DB_HOST` et `DB_PORT` configurables). À relire par l'équipe Docker ; à fusionner avant cette branche.
2. **Ports staging** : valeurs provisoires dans `intelliops_ports` (frontend 8080, agents 8001, PostgreSQL 5433, Qdrant 6335).
3. **Keycloak et sa base** : sur quelle VM ? (absent de la liste des VM du Livrable 1 ; provisoirement dans `docker-compose.vm-app.yml`).
4. **Images** : les manifestes Compose des VM doivent référencer le registre GitLab (`$CI_REGISTRY_IMAGE/<composant>:<étiquette>`) ; le projet est-il privé (jeton de déploiement `read_registry`) ?

Quand l'équipe répond : on modifie des `group_vars`, pas les rôles.

## 9. Ajouter un rôle de VM

1. Ajouter la VM dans `terraform.tfvars` (et le rôle dans la validation de `variables.tf`).
2. Créer `inventories/local/group_vars/<role>.yml` : `deploy_compose_fichiers`, `deploy_partage`, `base_ports_conteneurs` (`{ service: <clé de intelliops_ports> }`), et le fichier `docker-compose.vm-<role>.yml`.
3. Ajouter les ports du rôle dans `intelliops_ports` et `intelliops_services_par_groupe`.
4. Ajouter le groupe dans `playbooks/deploy.yml` à la bonne place dans l'ordre des dépendances.

## 10. Notes pour AWS (non décidées)

1. **D'où lancer Ansible vers AWS : option A, depuis `vm-controle`.** Statut : **recommandation à valider**, pas une décision de l'équipe.
   - Question ouverte : Tailscale, ou port 22 limité à l'IP publique de la box ?
   - Risque : si `base_controle_ip` est l'IP de la box et qu'elle change, `ufw` bloque l'accès SSH à toutes les instances (seule issue : la console AWS).
   - Alternative non retenue pour l'instant : lancer Ansible depuis la CI.
   - À prévoir : state Terraform distant (bucket S3), car `terraform.tfstate` n'est pas dans Git et sa perte empêche un `destroy` propre ; gestion de la clé SSH vers AWS (à recréer ou à partager de façon sûre).
2. **Variables communes et variables de plateforme.** Limite connue : les variables communes aux machines sont dans `inventories/local/group_vars/` et devraient être copiées pour AWS. À traiter quand `inventories/aws` sera créé, pas avant. Attention : les `group_vars` d'un dossier de playbook l'emportent sur ceux de l'inventaire. Vérifier la précédence obtenue avec `ansible-inventory --host <vm>`.
