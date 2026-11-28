# IntelliOps

Plateforme de supervision, d'analyse et de gestion des incidents (ENSA Tanger - GINF2).

| Composant | Techno                                    | Dossier     |
| --------- | ----------------------------------------- | ----------- |
| Frontend  | React 19 + Vite, servi par Nginx          | `frontend/` |
| Backend   | Laravel 13 (PHP 8.4), monolithe modulaire | `backend/`  |
| Agents    | FastAPI + LangGraph (Python 3.12)         | `agents/`   |

## Demarrage rapide

```bash
make init        # cree .env depuis .env.example
make key         # genere une cle Laravel -> coller dans BACKEND_APP_KEY du .env
make up          # demarre toute la stack (dev) ; migrations Laravel automatiques
make up-llm      # + Ollama (LLM local)
make help        # toutes les commandes
```

| Service     | URL (dev)                                    |
| ----------- | -------------------------------------------- |
| Frontend    | http://localhost:5173                        |
| Backend API | http://localhost:8080/api/v1 (sante : `/up`) |
| Agents API  | http://localhost:8000/health                 |
| Qdrant      | http://localhost:6333/dashboard              |
| Prometheus  | http://localhost:9090                        |
| Grafana     | http://localhost:3000                        |
| Mailpit     | http://localhost:8025                        |

Les ports se changent dans `.env` (`FRONTEND_PORT`, `BACKEND_PORT`, ...).

## Environnements Docker Compose

| Fichier                       | Role                                                                                       |
| ----------------------------- | ------------------------------------------------------------------------------------------ |
| `docker-compose.yml`          | Base commune : services, reseaux segmentes, volumes. Aucun port publie.                    |
| `docker-compose.override.yml` | Dev (charge automatiquement) : code monte, rechargement a chaud, ports publies.            |
| `docker-compose.prod.yml`     | Prod (`make prod`) : images `production`, durcissement, seuls frontend et Grafana publies. |

En production le frontend (Nginx) est le seul point d'entree : il sert l'application et relaie `/api` vers le backend (meme origine, pas de CORS). En dev, Vite fait le meme relais.

## Reseaux (segmentation)

Chaque service ne voit que ceux dont il a besoin : un conteneur compromis n'atteint pas le reste.

| Reseau           | Services                                                                                                           | Pourquoi                                                |
| ---------------- | ------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------- |
| `frontend-net`   | frontend, backend                                                                                                  | Relais `/api` : le frontend ne joint **que** le backend |
| `backend-net`    | backend, backend-migrate, backend-worker, agents-api, agents-worker, postgres, qdrant, ollama, mailpit, prometheus | Donnees, RAG, LLM, emails, collecte des metriques       |
| `monitoring-net` | prometheus, grafana                                                                                                | Grafana (expose en prod) ne joint que Prometheus        |

`backend` et `prometheus` sont les seuls services sur deux reseaux (ce sont les ponts). Un nouveau service doit etre rattache au(x) reseau(x) des services qu'il appelle.

## Base de donnees

Une seule instance PostgreSQL et une seule base (`POSTGRES_DB`), avec **un role et un schema par service** :

| Service | Role      | Schema    |
| ------- | --------- | --------- |
| Backend | `backend` | `backend` |
| Agents  | `agents`  | `agents`  |

Chaque role ne voit que son schema : pas de collision de tables, pas d'acces croise. Les services echangent leurs donnees par API (`BACKEND_API_URL`, `AGENTS_API_URL`), jamais par la base.
Roles et schemas sont crees par `infra/postgres/init/` a la premiere initialisation du volume ; sur un volume existant : `make db-init`.

**Journal d'audit** (`audit.audit_logs`, cree par `infra/postgres/init/02-audit.sql`) : appartient a l'administrateur ; `backend` et `agents` peuvent seulement **ajouter et lire** (UPDATE, DELETE, TRUNCATE refuses). Chaque ligne est chainee a la precedente par une empreinte SHA-256 : `select * from audit.verify_chain();` liste les lignes falsifiees (aucune ligne = journal intact).

**Donnees de dev** : en dev, `docker compose up` lance les migrations **et** les seeders (idempotents, refuses en production). Comptes crees, mot de passe `password` :

| Email                                                                               | Role                                                                      |
| ----------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `admin@intelliops.local`                                                            | admin (gere la plateforme, n'approuve pas)                                |
| `backend@`, `frontend@`, `devops@`, `security@`, `sysadmin@`, `ai@intelliops.local` | Responsable d'un type d'incident (seul a approuver ses actions sensibles) |

Contrat d'echange entre agents et backend : [docs/contrat-echange.md](docs/contrat-echange.md).

## Conventions Dockerfile (communes aux 3 composants)

- **Cibles identiques** : `development` (outils de dev, code monte), `test` (chaine qualite, rapports dans `/reports`), `production` (cible par defaut, image livree). Etapes internes eventuelles : `dependencies`, `build`.
- **Port 8080** dans tous les conteneurs applicatifs, dans toutes les cibles.
- **Images de base figees** a la version exacte **et a l'empreinte** (`php:8.4.28-apache-trixie@sha256:...`), jamais `latest` : un build d'aujourd'hui et un build dans 6 mois partent de la meme image, a l'octet pres. Aucun `apt-get upgrade` : les mises a jour (correctifs de securite) se font par une Merge Request qui change le tag et l'empreinte, testee par la CI.
- **Dependances verrouillees** : `composer.lock`, `package-lock.json`, `requirements.lock` (versions exactes + empreintes ; agents : `make agents-lock` apres modification de `requirements*.txt`).
- **Etape `build` interne** avant `production` : elle prepare tout, l'image livree ne fait que recopier le resultat.
- **Production** : utilisateur non-root, `HEALTHCHECK`, labels OCI, ni tests ni outils de dev.
- **Configuration** par variables d'environnement uniquement, passees explicitement par Compose (jamais de `.env` dans une image).

## Qualite et CI

```bash
make test            # les 3 composants via leur cible Docker "test"
make test-backend    # ou un seul
```

La CI GitLab suit la meme chaine pour chaque composant, independante des autres :

```
lint ─► test ─► build ─► scan ─► publish      + audit des dependances
```

| Etape      | Contenu                                                                                   |
| ---------- | ----------------------------------------------------------------------------------------- |
| `lint`     | Style en ~30 s, sans image Docker (Pint, ESLint + Prettier, Ruff)                         |
| `test`     | Cible Docker `test` : lint + types + tests + couverture                                   |
| `security` | Audit des dependances (composer / npm / pip-audit), Gitleaks                              |
| `quality`  | SonarQube (si `SONAR_HOST_URL` et `SONAR_TOKEN` sont definis)                             |
| `build`    | Image de production poussee dans le registre GitLab, taguee par commit                    |
| `scan`     | Trivy sur cette image                                                                     |
| `publish`  | Tag `dev` / `latest` / version sur l'image deja testee (branches `dev`, `main`, tags git) |

Fichiers : `.gitlab-ci.yml` (point d'entree) et `ci/` (`templates.yml`, un fichier par composant, `global.yml`).
Un composant ne passe dans le pipeline que si son dossier a change. Un pipeline programme hebdomadaire (CI/CD > Schedules) relance audits et Trivy.

## Documentation et contrat API

Le projet IntelliOps adopte une approche **Contract-first** avec OpenAPI 3.1 et Swagger UI.

Le contrat API est centralisé dans `docs/openapi.yaml`.

### Démarrer Swagger UI

```bash
docker compose up -d swagger-ui
```

La documentation est accessible à l'adresse : http://localhost:8081

Swagger UI est disponible uniquement en développement.

### Ajouter ou modifier une API

1. Définir le contrat avec les développeurs frontend et backend.
2. Mettre à jour `docs/openapi.yaml`.
3. Implémenter les endpoints conformément au contrat.
4. Vérifier les requêtes et les réponses depuis Swagger UI.
5. Soumettre les modifications via une Merge Request GitLab.

### Tester les endpoints protégés

1. Exécuter `GET /sanctum/csrf-cookie`.
2. Exécuter `POST /api/v1/users/login` avec un compte de test.
3. Tester les endpoints nécessitant une authentification.
4. Exécuter `POST /api/v1/users/logout` pour fermer la session.

Les cookies de session et le header CSRF sont gérés automatiquement. Le reverse proxy Nginx transmet les requêtes au backend Laravel sans nécessiter de configuration CORS supplémentaire.
