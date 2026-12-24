# IntelliOps
Plateforme de supervision, d'analyse et de gestion des incidents (ENSA Tanger - GINF2).

| Composant | Techno | Dossier |
|---|---|---|
| Frontend | React 19 + Vite, servi par Nginx | `frontend/` |
| Backend | Laravel 13 (PHP 8.4), monolithe modulaire | `backend/` |
| Agents | FastAPI + LangGraph (Python 3.12) | `agents/` |

## Demarrage rapide
```bash
make init        # cree .env depuis .env.example
make key         # genere une cle Laravel -> coller dans BACKEND_APP_KEY du .env
make up          # demarre toute la stack (dev) ; migrations Laravel automatiques
make up-llm      # + Ollama (LLM local)
make up-monitoring # + monitoring : Prometheus, Grafana, Alertmanager, exporters
make help        # toutes les commandes
```

| Service | URL (dev) |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8080/api/v1 (sante : `/up`) |
| Agents API | http://localhost:8000/health |
| Qdrant | http://localhost:6333/dashboard |
| Prometheus (`make up-monitoring`) | http://localhost:9090 |
| Grafana (`make up-monitoring`) | http://localhost:3000 (voir `docs/architecture/monitoring.md`) |
| Alertes du monitoring (dev) | Mailpit, http://localhost:8025 |
| Mailpit | http://localhost:8025 |

Les ports se changent dans `.env` (`FRONTEND_PORT`, `BACKEND_PORT`, ...).

## Environnements Docker Compose
| Fichier | Role |
|---|---|
| `docker-compose.yml` | Base commune : services, reseaux segmentes, volumes. Aucun port publie. |
| `docker-compose.override.yml` | Dev (charge automatiquement) : code monte, rechargement a chaud, ports publies. |
| `docker-compose.prod.yml` | Prod (`make prod`) : images `production`, durcissement, seul le portier HTTPS (Traefik, 80 et 443) est publie : il mene au frontend, au staging (adresses autorisees) et a l'entree des webhooks (`docs/architecture/https.md`). Grafana sur 127.0.0.1 : tunnel SSH ou VPN ; Qdrant exige `QDRANT_API_KEY` ; serveur email obligatoire et chiffre, le staging garde tout dans sa boite de test (`docs/architecture/emails.md`). Staging : jamais de donnees de la prod, base au nom `..._staging` verifiee au demarrage (`docs/architecture/donnees-staging.md`). Premier administrateur : `php artisan users:invite-admin` (`docs/architecture/premier-admin.md`). |

En production le portier HTTPS (Traefik) est la seule porte ouverte ; derriere lui, le frontend (Nginx) sert l'application et relaie `/api` vers le backend (meme origine, pas de CORS). En dev, Vite fait le meme relais.

## Reseaux (segmentation)
Chaque service ne voit que ceux dont il a besoin : un conteneur compromis n'atteint pas le reste.

| Reseau | Services | Pourquoi |
|---|---|---|
| `frontend-net` | frontend, backend | Relais `/api` : le frontend ne joint **que** le backend |
| `backend-net` | backend, backend-internal, backend-migrate, backend-worker, agents-api, agents-worker, postgres, qdrant, ollama, mailpit, prometheus, postgres-exporter | Donnees, RAG, LLM, emails, collecte des metriques. `backend-internal` (routes internes des agents) n'est **que** sur ce reseau : ni le frontend ni Internet ne le joignent |
| `monitoring-net` | prometheus, grafana, alertmanager, cadvisor, node-exporter, mailpit (dev) | Grafana ne joint que Prometheus ; Alertmanager envoie les alertes (Mailpit en dev) |
| `edge` (prod) | traefik, frontend, webhook-gateway | Le portier HTTPS ne joint que le frontend et l'entree des webhooks. Plusieurs VM : un reseau par environnement (`intelliops-edge-prod`, `intelliops-edge-staging`) |
| `webhooks-net` | webhook-gateway, agents-api | Entree des webhooks des sources (fermee par defaut, `docs/architecture/sources.md`) : elle ne joint **que** les agents |

`backend`, `agents-api`, `prometheus` et `mailpit` (dev) sont des ponts entre deux reseaux ; en prod, `frontend` et `webhook-gateway` aussi (reseau `edge` du portier). Un nouveau service doit etre rattache au(x) reseau(x) des services qu'il appelle.

## Base de donnees
Une seule instance PostgreSQL et une seule base (`POSTGRES_DB`), avec **un role et un schema par service** :

| Service | Role | Schema |
|---|---|---|
| Backend | `backend` | `backend` |
| Agents | `agents` | `agents` |
| Monitoring (postgres-exporter) | `monitoring` | aucun : statistiques seulement (`pg_monitor`) |

Chaque role ne voit que son schema : pas de collision de tables, pas d'acces croise. Les services echangent leurs donnees par API (`BACKEND_API_URL`, `AGENTS_API_URL`), jamais par la base.
Roles et schemas sont crees par `infra/postgres/init/` a la premiere initialisation du volume ; sur un volume existant : `make db-init`.

**Journal d'audit** (`audit.audit_logs`, cree par `infra/postgres/init/02-audit.sql`) : appartient a l'administrateur ; `backend` peut seulement **ajouter et lire** ; `agents` n'a aucun acces au journal (UPDATE, DELETE, TRUNCATE refuses). Chaque ligne est chainee a la precedente par une empreinte SHA-256 : `select * from audit.verify_chain();` liste les lignes falsifiees (aucune ligne = journal intact).

**Sauvegardes** (production) : pgBackRest envoie chaque modification au fil de l'eau (au pire une minute perdue) vers un stockage S3 externe, chiffre et non effacable depuis le serveur ; retour possible a n'importe quelle minute des 30 derniers jours ; test de restauration automatique chaque semaine, avec verification du journal d'audit. Staging : aucune sauvegarde. Guide et procedures de restauration : [docs/architecture/sauvegardes.md](docs/architecture/sauvegardes.md).

**Donnees de dev** : en dev, `docker compose up` lance les migrations **et** les seeders (idempotents, refuses en production). Comptes crees, mot de passe `password` :

| Email | Role |
|---|---|
| `admin@intelliops.local` | admin (gere la plateforme, n'approuve pas) |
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
make test            # les 3 composants via leur cible Docker "test", + la base
make test-backend    # ou un seul
make test-db         # base PostgreSQL (journal d'audit) sur un PostgreSQL jetable
make test-sauvegarde # sauvegardes PostgreSQL : restauration, derniere minute, sinistre, sabotages
make test-webhooks   # entree des webhooks : signature, adresses, limites (9 sources)
```
**Tests Backend** : `make test-backend` cree automatiquement un PostgreSQL
jetable sur un reseau Docker isole, initialise avec les scripts
`infra/postgres/init`, comme en production. La chaine qualite execute Pint,
PHPStan, Deptrac et PHPUnit. Le rapport de couverture est disponible dans
`reports/backend/coverage.xml`. Les conteneurs, volumes anonymes et reseau
temporaires sont supprimes en fin d'execution, meme en cas d'echec.
La base de developpement reste intacte et aucune configuration PostgreSQL
manuelle n'est necessaire.
La CI GitLab suit la meme chaine pour chaque composant, independante des autres :

```
lint ─► test ─► build ─► scan ─► publish      + audit des dependances
```

| Etape | Contenu |
|---|---|
| `lint` | Style en ~30 s, sans image Docker (Pint, ESLint + Prettier, Ruff) |
| `test` | Cible Docker `test` : lint + types + tests + couverture |
| `security` | Audit des dependances (composer / npm / pip-audit), **bloquant** ; Gitleaks |
| `quality` | SonarQube (si `SONAR_HOST_URL` et `SONAR_TOKEN` sont definis) |
| `build` | Image de production poussee dans le registre GitLab, taguee par commit |
| `scan` | Trivy sur cette image : **bloque** si une faille HIGH ou CRITICAL a un correctif |
| `publish` | Tag `dev` / `latest` / version sur l'image deja testee (branches `dev`, `main`, tags git) |

Fichiers : `.gitlab-ci.yml` (point d'entree) et `ci/` (`templates.yml`, un fichier par composant, `global.yml`).
Les jobs des composants se declenchent selon les fichiers modifies.
Les tests Backend se declenchent aussi lors de modifications du script
`scripts/test-backend.sh`, de `infra/postgres/init` ou de `docker-compose.yml`. Un pipeline programme hebdomadaire (CI/CD > Schedules) relance audits et Trivy.

### Une faille bloque le pipeline : que faire ?

GitLab CI et GitHub Actions appliquent les memes regles.

| Job rouge | Correction |
|---|---|
| `audit-backend` | `composer update <paquet> --with-dependencies`, puis `make test-backend` |
| `audit-frontend` | `npm audit fix` dans `frontend/`, puis `make test-frontend` |
| `audit-agents` | Relever la version dans `agents/requirements.txt`, `make agents-lock`, puis `make test-agents` |
| Scan Trivy d'une image | Relancer un nouveau pipeline : l'image est reconstruite avec les derniers correctifs du systeme. Si la faille reste, mettre a jour l'image de base dans le Dockerfile |

Renovate propose deja la plupart de ces mises a jour chaque semaine : regarder d'abord ses merge requests.

**Pas encore de correctif ?** Une exception ne concerne qu'une seule faille, avec une raison et une date de
fin, dans une merge request relue. Ne jamais remettre un job en non bloquant.

| Outil | Ou ecrire l'exception |
|---|---|
| Trivy | `.trivyignore.yaml` (`expired_at` : elle s'arrete seule) |
| Composer | `backend/composer.json`, `config.audit.ignore` (la raison et la date dans le texte) |
| pip-audit | `agents/audit-exceptions.txt` (`ID DATE_DE_FIN RAISON` : elle s'arrete seule) |

### Scan DAST (OWASP ZAP)

`make test-zap` lance le vrai frontend derriere le vrai portier HTTPS (Traefik), puis
OWASP ZAP en mode *baseline* : il lit les pages et les en-tetes, sans attaque.
Rapports dans `reports/zap/` (HTML, JSON, Markdown).

| Quand | Ou |
|---|---|
| Modification du frontend, du portier ou de ZAP | Job `test-zap` (GitLab et GitHub) |
| Chaque semaine | `test-zap`, plus `zap-staging` / `zap-prod` si `ZAP_STAGING_URL` / `ZAP_PROD_URL` sont definies (HTTPS obligatoire) |

Les regles sont dans `infra/zap/regles.conf`, une par ligne, separees par des tabulations :
`ID<TAB>FAIL|WARN|IGNORE<TAB>(raison)`. `FAIL` bloque le pipeline, `WARN` est affiche dans
le rapport, `IGNORE` est masque. Toute regle `IGNORE` doit avoir une raison.

Un job ZAP rouge : ouvrir `zap.html` de l'artefact, corriger l'en-tete en cause
(souvent `frontend/docker/nginx.conf`), puis relancer `make test-zap`. Une politique CSP
modifiee doit etre verifiee dans un vrai navigateur (console sans erreur).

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
