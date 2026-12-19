# Données du staging

Le staging est la salle de répétition : on y joue la vraie configuration de production, avec
de **fausses données**. Il est moins protégé que la production (plus de personnes y accèdent,
on y teste du code pas encore validé).

## Règles

| Règle | Pourquoi |
|---|---|
| **Jamais de copie des données de production** vers le staging (base, Qdrant, sauvegardes, journaux) | La production contient des données personnelles (noms, emails), le journal d'audit et des journaux de CI qui peuvent contenir des secrets |
| Staging **vide au départ**, rempli par les testeurs avec des données fictives | Aucun risque de fuite |
| Données de démonstration (comptes `password`) **interdites** | Bloquées par `APP_ENV=production`, aussi en staging (`DatabaseSeeder`) |
| **Tous les secrets différents** de ceux de la production : mots de passe des bases, `BACKEND_APP_KEY`, `QDRANT_API_KEY`, secrets Keycloak, secrets des webhooks, mots de passe du monitoring | Une fuite du staging n'ouvre pas la production. Avec la même `BACKEND_APP_KEY`, une session du staging serait valable en production |
| **Nom de base différent** : `POSTGRES_DB` contient `staging` (par exemple `intelliops_staging`) | Les deux bases sont sur la même VM. Si le staging se trompe de port, il ne trouve pas sa base au lieu d'écrire dans celle de la production |

## Contrôle au démarrage

`docker-compose.staging.yml` lance d'abord `verif-staging`, un petit conteneur sans réseau. Il
refuse de démarrer si :

- `POSTGRES_DB` ne contient pas `staging` ;
- `INTELLIOPS_ENV` ne vaut pas `staging`.

S'il refuse, la base (vm-data), les migrations et les agents (vm-app) **ne démarrent pas**. Le
message dit pourquoi : `docker compose logs verif-staging`.

Vérifié par `scripts/test-monitoring-vm.sh` (job CI `lint-compose`).

## Ce que l'équipe cloud doit faire

- Inventaire staging : `POSTGRES_DB: intelliops_staging` (et un nom sans `staging` en production).
- Coffre de secrets : des valeurs **générées séparément** pour chaque environnement, jamais
  copiées de l'un à l'autre.
- Aucune tâche (Ansible, script, sauvegarde) qui restaure des données de production dans le
  staging.
