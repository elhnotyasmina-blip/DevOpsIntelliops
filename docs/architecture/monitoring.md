# Monitoring (Prometheus, Grafana, Alertmanager)

Surveillance de la **plateforme** IntelliOps : conteneurs, base de données, serveur, activité
de l'application (mesures métier), et alertes quand quelque chose ne va pas.

| Qui | Accès |
|---|---|
| Équipe projet (développement) | Chacun son monitoring local, sur sa machine |
| Responsables de production | Le monitoring de production. **Ils** choisissent l'accès, les comptes et les destinataires des alertes ; le projet livre une installation sûre par défaut, réglable dans `.env` |
| Utilisateurs de l'application (admin, membres IT) | Aucun accès : ils voient l'état des agents dans Paramètres > IA |

> Ne pas confondre avec `SourceType::PROMETHEUS` : là, un Prometheus **surveillé** envoie
> ses alertes à IntelliOps (agent 1). Cette page parle du Prometheus **qui nous surveille**.

## Architecture

```
cAdvisor ─────────┐  (conteneurs)
postgres-exporter ┤  (base de données)          ┌──▶ Grafana (tableaux de bord)
node-exporter ────┼──▶ Prometheus ──────────────┤
agents-api ───────┤  (collecte toutes les 15 s, └──▶ Alertmanager ──▶ email / Teams
backend-internal ─┤   règles d'alerte)                              (Mailpit en dev)
backend :9102 ────┘
  backend-internal : mesures métier + requêtes HTTP des agents (60 s, jeton Keycloak)
  backend :9102    : requêtes HTTP des utilisateurs (porte dédiée, jeton Keycloak)
```

Aucun de ces services n'a de port publié, sauf Grafana (`127.0.0.1` par défaut).

| Service | Rôle | Réseau |
|---|---|---|
| Prometheus | Collecte et garde les mesures, évalue les règles d'alerte | `backend-net`, `monitoring-net` |
| Grafana | Tableaux de bord | `monitoring-net` (+ `grafana-net` en production) |
| Alertmanager | Regroupe et envoie les alertes | `monitoring-net` (+ `alertes-net` en production) |
| cAdvisor | Mémoire, processeur, arrêts par manque de mémoire de chaque conteneur | `monitoring-net` |
| postgres-exporter | Base en vie, connexions, taille, transactions | `backend-net` |
| node-exporter | Disque, mémoire, processeur du serveur | `monitoring-net` |
| backend-internal | Mesures métier et requêtes HTTP des agents : `GET /api/v1/internal/metrics` | `backend-net` |
| backend (porte 9102) | Requêtes HTTP des utilisateurs : `GET /metrics`, porte dédiée jamais publiée | `backend-net`, `frontend-net` |

**En production, `monitoring-net` est fermé** (`internal: true`) : un conteneur qui n'est que
dedans ne peut pas joindre Internet. Seuls ceux qui doivent sortir ont **leur propre** réseau de sortie :

| Réseau de sortie | Conteneur | Pourquoi |
|---|---|---|
| `alertes-net` | Alertmanager | Envoyer les emails (et Teams, la sentinelle) |
| `grafana-net` | Grafana | Son port publié (Docker ne publie rien sur un réseau fermé) et le SSO |
| `reception-net` | Réception (plusieurs VM) | Son port publié, 9443 |

Prometheus piraté, cAdvisor ou node-exporter piratés : aucune sortie. Alertmanager piraté :
il sort, mais sans voir le réseau de Grafana. Un réseau Docker décide **qui** sort, pas **vers où** :
le pare-feu de la VM limite les destinations (email, Keycloak). Le dev ne change pas (Mailpit).
Vérifié par `scripts/test-monitoring-vm.sh`.

## Développement

```sh
make up-monitoring          # = docker compose --profile monitoring up -d
make test-monitoring        # règles d'alerte, configurations, tableaux de bord
```

| Outil | Adresse |
|---|---|
| Grafana | http://localhost:3000 (`GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` du `.env`) |
| Prometheus | http://localhost:9090 (*Status > Targets* : état des cibles) |
| Alertes | Mailpit, http://localhost:8025 |

- Le monitoring ne démarre pas avec `make up` : il prend de la mémoire et ne sert pas à tout le monde.
- Volume PostgreSQL créé avant le monitoring : créer le rôle `monitoring` une fois avec `make db-init`.
- Conservation en dev : 7 jours, 2 Go maximum.
- La cible `agents` est en panne tant que `agents-api` n'est pas démarré, et l'alerte arrive dans Mailpit : c'est normal.
  Pareil pour les cibles `backend-internal` et `backend-public` sans ces conteneurs et `keycloak`.
- Royaume Keycloak créé avant les mesures métier (client `intelliops-prometheus` absent, cible
  `backend-*` en erreur 401) : `docker compose up -d --force-recreate keycloak` (le dev réimporte
  `infra/keycloak/` à la création).
- Ne pas mettre `PROMETHEUS_CLIENT_SECRET` dans le `.env` de dev : Prometheus lit la valeur de
  `monitoring/prometheus/dev-only-client-secret`, Keycloak doit avoir la même.
- Un nouveau fichier de tableau de bord n'apparaît pas tout seul sur Docker Desktop : `docker compose restart grafana`.
- Sur Docker Desktop, node-exporter voit la machine virtuelle de Docker **et les disques Windows partagés** (`/mnt/host/c`) : un disque C: presque plein déclenche réellement l'alerte.

## Ce qui est surveillé

### Tableaux de bord (dossier *IntelliOps* dans Grafana)

| Tableau de bord | Répond à |
|---|---|
| **Conteneurs** | Quel conteneur consomme trop de mémoire ou de processeur ? Lequel a été arrêté par manque de mémoire ou vient de redémarrer ? |
| **PostgreSQL** | La base est-elle en vie ? Trop de connexions ? Combien elle grossit ? Beaucoup de transactions annulées ? |
| **Serveur** | Le disque va-t-il être plein ? La mémoire et le processeur suffisent-ils ? |
| **Backend HTTP** | Combien de requêtes ? Quelle part en erreur 500 ? Quelles routes sont lentes ou en erreur ? Côté utilisateurs (`backend-public`) et côté agents (`backend-internal`) |
| **IntelliOps** | Combien d'incidents ouverts, de critiques ? Des actions attendent-elles une validation, certaines ont-elles expiré ? Les notifications partent-elles ? Une source n'envoie-t-elle plus rien ? Des tentatives d'injection, des connexions refusées en rafale ? |
| **Alertes** | Quelles alertes sont en cours, en production et en staging ? Le seul endroit où voir celles de staging |

Sur plusieurs VM, une liste **Environnement** en haut des tableaux choisit production, staging ou les deux.

### Mesures métier (`GET /api/v1/internal/metrics`)

Le backend compte ce qui se passe dans l'application. **Des nombres seulement** : jamais un
identifiant, un nom, un e-mail, une IP ni un texte. Le détail reste dans l'application et dans le
journal d'audit (administrateur).

| Mesure | Étiquettes | Ce que c'est |
|---|---|---|
| `intelliops_events` | `source_type`, `status` | Événements enregistrés |
| `intelliops_events_suspected_injection_24h` | `source_type` | Événements marqués `SUSPECTED_INJECTION` (24 h) |
| `intelliops_incidents` | `severity`, `status` | Incidents |
| `intelliops_incidents_by_method` | `method` | Incidents analysés par les règles (`RULE`) ou le LLM |
| `intelliops_approvals` | `status` | Demandes d'approbation |
| `intelliops_approvals_expired` | — | En attente après le délai de validation (30 min) |
| `intelliops_approvals_expired_15m` | — | Délai expiré dans les 15 dernières minutes, sans décision |
| `intelliops_notifications_24h` | `channel`, `status` | Notifications (24 h) |
| `intelliops_notifications_failed_15m` | `channel` | Notifications en échec (15 min) |
| `intelliops_users` | `status` | Comptes utilisateurs |
| `intelliops_login_failures_15m` | — | Connexions refusées (journal d'audit, 15 min) |
| `intelliops_agent_scope_denied_15m` | — | Agents refusés faute de droit (journal d'audit, 15 min) |
| `intelliops_last_event_timestamp_seconds` | `source_type` | Date de réception du dernier événement (absente tant que la source n'a rien envoyé) |
| `intelliops_audit_altered_rows` | — | Lignes modifiées ou supprimées trouvées par la dernière vérification du journal d'audit (absente si jamais vérifié) |
| `intelliops_audit_last_verification_timestamp_seconds` | — | Date de cette vérification (0 : jamais) |
| `intelliops_metrics_collector_success` | `collector` | Lecture des mesures d'un module réussie (1) ou en erreur (0) |

Chaque comptage par valeur connue (enum) est exposé, même à 0 : une alerte « > 0 » reste évaluable.

Le journal d'audit n'est pas revérifié à chaque lecture (il faudrait tout relire) : `audit:verify`
(chaque nuit à 2 h UTC, ou `make audit-verify`) garde son dernier résultat dans le cache Laravel (en base).
Vider le cache l'efface : « jamais vérifié » jusqu'à la vérification suivante.

Qui peut les lire : seulement le client Keycloak **`intelliops-prometheus`** (droit
`metrics:read`), comme les agents (même vérification du jeton). La route n'existe que sur
`backend-internal` (réseau `backend-net`) : le backend public répond 404. Les agents n'ont pas
ce droit (403). Le secret du client est remis à Prometheus en **fichier**
(`/run/secrets/prometheus_client_secret`), jamais en variable d'environnement.

Code : `app/Shared/Metrics/` (format, registre) ; chaque module déclare ses mesures
(`metricsCollectors()` de son provider, dossier `Metrics/`), sans dépendre des autres (Deptrac).
Un module en erreur n'empêche pas les autres ; l'erreur va dans les logs, pas dans la réponse.

### Requêtes HTTP (décisions B1 à B4)

Chaque requête du backend est comptée par un middleware global (`RecordHttpMetrics`) :

| Mesure | Étiquettes |
|---|---|
| `intelliops_http_requests_total` (compteur) | `route`, `method`, `status` |
| `intelliops_http_request_duration_seconds` (histogramme, paliers 0,05 à 10 s) | `route`, `method` |

| Étiquette | Valeurs | Pourquoi |
|---|---|---|
| `route` | **Nom** de la route (`incidents.show`) ; `aucune` = adresse inconnue (404) ; `sans_nom` | Jamais l'adresse (`/incidents/4521`) : une série par incident ferait exploser Prometheus, et un robot qui essaie 10 000 adresses ne crée qu'une ligne |
| `method` | `GET`, `HEAD`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`, sinon `OTHER` | Une méthode inventée ne crée pas de série |
| `status` | `2xx`, `3xx`, `4xx`, `5xx` | La famille suffit aux alertes ; le détail est dans les logs |

Jamais d'IP, d'utilisateur, de paramètres ni de navigateur. Non comptées : `/up` (contrôle de
santé de Docker) et les routes des mesures.

| Décision | Choix | Pourquoi |
|---|---|---|
| **B1** Stockage | **APCu** (extension PHP, mémoire partagée par les processus Apache d'un conteneur) | PHP efface sa mémoire après chaque requête : il faut un tableau commun. Pas de nouveau service, ni secret, ni réseau (Redis en aurait demandé) |
| **B2** Lecture du backend public | **Porte 9102 gérée par Apache** (`backend/docker/apache.conf`) | Voir ci-dessous |
| **B3** Code | **Le nôtre** (`app/Shared/Metrics/Http/`), sans nouvelle dépendance | Petit besoin, format déjà écrit pour les mesures métier |
| **B4** Étiquettes | Celles du tableau ci-dessus | Bornées, sans donnée personnelle |

Protections de la porte 9102 (B2) :

| Faille possible | Protection |
|---|---|
| Le port 9102 est joignable par **tous** les conteneurs des réseaux du backend, y compris le frontend (Docker ne filtre pas un port par réseau) | Le **jeton Keycloak** est obligatoire : c'est la vraie protection |
| Faire croire qu'on arrive par la porte 9102 avec l'en-tête `Host: backend:9102` | C'est **Apache** qui le dit (`SetEnv INTELLIOPS_METRICS_PORT`), jamais l'en-tête ni `getPort()` de Laravel (écrits par le visiteur). Le port 8080 répond 404 sur `/metrics`. Testé |
| Le backend public accepterait des jetons d'agents | Sur le backend public, seul `intelliops-prometheus` est accepté (`services.keycloak.public_allowed_clients`). Testé |
| Publier le port par erreur (`ports: 9102`) | La CI le refuse (`lint-compose`), et le jeton reste obligatoire |
| Les noms des routes révèlent la structure de l'application | Jeton obligatoire ; aucune donnée personnelle |

Le backend public ne sert que ses compteurs HTTP sur la porte 9102 ; les mesures métier sont
lues sur `backend-internal`, pas deux fois. Chaque conteneur a son propre APCu : avec plusieurs
copies du backend, Prometheus devra lire chaque copie. Les compteurs repartent de 0 au
redémarrage du conteneur (Prometheus le gère).

### Alertes (`monitoring/prometheus/rules/alerts.yml`)

| Alerte | Quand | Gravité |
|---|---|---|
| `TargetDown` | Une cible ne répond plus depuis 2 min | critique |
| `PostgresDown` | `pg_up = 0` depuis 1 min | critique |
| `DiskFull` | Disque à plus de 95 % depuis 2 min | critique |
| `DiskAlmostFull` | Disque à plus de 85 % depuis 10 min | avertissement |
| `ContainerOomKilled` | Un conteneur arrêté par manque de mémoire | avertissement |
| `PostgresTooManyConnections` | Plus de 80 % des connexions utilisées depuis 5 min | avertissement |
| `NotificationsFailing` | Une notification en échec dans les 15 dernières minutes (par canal) | avertissement |
| `ApprovalExpired` | Une action sensible n'a pas été validée à temps (15 dernières minutes) | avertissement |
| `ManyLoginFailures` | Plus de 20 connexions refusées en 15 min | avertissement |
| `HttpErrorRateHigh` | Plus de 5 % des requêtes en erreur 500 **et** au moins 5 erreurs en 5 min, depuis 5 min (par conteneur) | critique |
| `HttpSlow` | Les 5 % de requêtes les plus lentes au-dessus de 2 s, avec au moins 1 requête par minute, depuis 10 min (sans le test du LLM ni l'export des utilisateurs, lents par nature) | avertissement |
| `AuditLogAltered` | La dernière vérification du journal d'audit a trouvé au moins une ligne modifiée ou supprimée (tout de suite). Reste active jusqu'à une vérification sans problème. L'email donne le nombre, jamais les lignes | critique |
| `MetricsCollectorFailing` | Les mesures d'un module illisibles depuis 5 min (ses alertes se tairaient) | avertissement |
| `Watchdog` | **Toujours**, exprès : si elle s'arrête, la chaîne d'alerte est en panne | — |

**En production seulement** (`monitoring/prometheus/rules-prod/production.yml`, monté par
`docker-compose.prod.yml`). En dev, on n'allume pas tous les services et le poste est éteint la
nuit : elles sonneraient pour rien.

| Alerte | Quand | Gravité |
|---|---|---|
| `ContainerMissing` | Il manque un conteneur du projet depuis environ 3 min (frontend, backend, agents, PostgreSQL, Keycloak, Qdrant ; pas Ollama, optionnel) | critique |
| `ContainerRestartLoop` | Plus de 3 redémarrages d'un conteneur en 15 min : il semble allumé, mais plante sans arrêt | avertissement |
| `AuditNotVerified` | Journal d'audit non vérifié depuis 26 h (la nuit + 2 h de marge) : le planificateur est sans doute bloqué | avertissement |
| `NoEventsReceived` | Aucun événement, de **toutes** les sources, depuis 3 jours. Ne peut pas sonner avant le premier événement reçu. Une seule source silencieuse ne sonne pas : un dépôt sans commit n'est pas une panne (voir le panneau « Dernier événement par source ») | avertissement |

Envoi : critique tout de suite (rappel toutes les heures), avertissement regroupé (rappel toutes
les 4 heures). `DiskFull` masque `DiskAlmostFull` pour le même disque. La sentinelle n'est
jamais envoyée par email.

Chaque règle a ses tests (`monitoring/prometheus/tests/`) : l'alerte sonne
quand il faut et pas avant, et pas pour une erreur isolée quand il y a peu de trafic (alertes HTTP). Toute modification d'une règle passe par ces tests (CI).

### Limites connues

| Limite | Raison |
|---|---|
| Conteneurs repérés par image et identifiant (12 caractères, comme `docker ps`), pas par nom | cAdvisor passe par containerd : le module Docker de cAdvisor ne lit pas les images rangées par containerd (Docker Desktop, Docker Engine 29). Essayé le 11/12/2026 : garder seulement l'étiquette `com.docker.compose.service` (`--whitelisted_container_labels`) ne donne rien, Docker ne la transmet pas à containerd |
| `ContainerMissing` compte par image : elle dit « il manque 1 backend », pas lequel (`docker compose ps -a` le dit) | Même raison : pas de nom de service dans cAdvisor |
| Un autre projet sur le même serveur avec la même image (`postgres`, `qdrant`, `keycloak`) est compté avec les nôtres, et peut cacher l'arrêt d'un conteneur | Même raison. Pour `postgres`, `PostgresDown` surveille aussi la base de l'application |
| Un conteneur allumé mais bloqué n'est pas vu par `ContainerMissing` | cAdvisor voit qu'il tourne, pas s'il travaille. `TargetDown`, `HttpErrorRateHigh` et `AuditNotVerified` en couvrent une partie |
| Pas de réseau par conteneur | Il faudrait donner à cAdvisor (qui tourne en root) la vue sur tous les processus de la machine (`pid: host`) : il pourrait lire leurs variables d'environnement, donc les mots de passe des autres services. Refusé |
| Pas de réseau du serveur | node-exporter sans `network_mode: host`, sinon il écouterait sur toutes les adresses du serveur |
| « Mémoire / limite » vide en dev | Aucune limite de mémoire en dev ; en production, chaque service a sa limite |
| « Nouveaux événements par heure » vide la première heure | Le graphique compare avec la valeur d'il y a une heure |
| Pas de tableau de bord des agents IA | Les agents n'exposent que les chiffres de base de Python ; `agents-worker` n'est pas mesuré. Propositions à l'équipe IA : `docs/architecture/monitoring-agents.md` |

## Règles de sécurité

| Règle | Comment |
|---|---|
| Fermé par défaut | Aucun port publié sauf Grafana, sur `127.0.0.1` |
| Pas de donnée personnelle ni de secret dans les mesures | Étiquettes limitées (image, route, gravité...). Mesures métier : des comptages, étiquettes = valeurs d'enum seulement (vérifié par les tests du backend). cAdvisor : `--store_container_labels=false` (les étiquettes et variables des conteneurs peuvent contenir des secrets) |
| Peu de valeurs par étiquette | Nom de la route, jamais l'URL avec un numéro (`incidents.show`, pas `/incidents/4521`) |
| Moindre privilège | Rôle PostgreSQL `monitoring` : `pg_monitor` seulement (refusé sur `backend`, `agents`, `audit`). Exporters sous `nobody`, en lecture seule. cAdvisor : seulement `/sys` et le socket containerd |
| Grafana fermé | Pas d'inscription libre, pas d'anonyme, mot de passe fort exigé, rôle Viewer par défaut, blocage après 5 mots de passe faux, sessions de 2 h sans activité (12 h maximum), aucun appel vers Internet (statistiques, mises à jour, plugins, Gravatar) |
| Secrets hors de Git et hors des variables | Fichiers dans `secrets/` (production), lus par Grafana et Alertmanager eux-mêmes |
| Pas de configuration injectable | `render.sh` vérifie chaque valeur du `.env` avant de l'écrire dans la configuration d'Alertmanager (guillemets, retours à la ligne, caractères spéciaux refusés) |
| Production durcie | `no-new-privileges`, système de fichiers en lecture seule, limites de mémoire et de processeur pour chaque service |
| Démarrage refusé si un réglage obligatoire manque | Compose refuse sans `MONITORING_DB_PASSWORD` ni `ALERT_*` ; Prometheus refuse sans fichier secret ; Grafana refuse sans fichier de mot de passe (sinon Docker crée un dossier vide et Grafana démarrerait avec `admin` / `admin`, vérifié) |

Risque accepté et documenté : **cAdvisor** lit le socket de containerd, qui permet de commander
les conteneurs. Il n'a aucun port, est en lecture seule et seul Prometheus le joint. Pour le
désactiver en production : retirer le service `cadvisor` (`docker compose ... stop cadvisor`) et
sa cible dans `monitoring/prometheus/prometheus.yml`.

## Tableaux de bord : dans Git

Un tableau de bord créé à la souris n'existe que dans le volume `grafana_data` de sa machine.
Les nôtres sont des **fichiers JSON** dans `monitoring/grafana/provisioning/dashboards/`,
chargés au démarrage et **verrouillés** : impossible de les enregistrer ou de les supprimer depuis
l'interface, même en administrateur (un compte volé ne peut pas déplacer ni éteindre la « caméra »).

Modifier un tableau de bord :

1. Le modifier dans son Grafana local (sans enregistrer : c'est refusé, c'est voulu).
2. *Export > Export as JSON*, **sans** cocher *Export for sharing externally* (sinon la source
   de données est remplacée par une variable, et les graphiques sont vides une fois chargés).
3. Remplacer le fichier dans `monitoring/grafana/provisioning/dashboards/`.
4. `make test-monitoring`, puis merge request avec une phrase et une **capture d'écran**.
5. Les autres : `git pull` puis `docker compose restart grafana`.

| Règle d'équipe | Pourquoi |
|---|---|
| Pas exporté = pas fait | Une modification non exportée est perdue |
| Un tableau de bord = un fichier ; se dire qui travaille sur lequel | Les conflits Git sur un JSON sont difficiles à résoudre |
| Source de données `uid: prometheus` | Identifiant fixe : un tableau de bord exporté fonctionne partout (vérifié par la CI) |

## Production et staging sur plusieurs VM

4 VM (app, data, llm, monitoring), séparées par un pare-feu. **Production et staging tournent sur
les mêmes VM** : la production toujours, staging **à la demande** (allumé pour tester, puis arrêté).
Une seule supervision, sur vm-monitoring, pour les deux.

### Principe

Sur chaque VM, un **collecteur** (Prometheus en mode agent) lit les services de **sa** machine et
**envoie** les mesures au Prometheus central, à travers une **réception** (nginx).

```
vm-app    collecteur prod     : backend, agents + machine et conteneurs ─┐
          collecteur staging  : backend, agents ─────────────────────────┤
vm-data   collecteur prod     : PostgreSQL + machine et conteneurs ──────┤ HTTPS + mot de passe
          collecteur staging  : PostgreSQL ──────────────────────────────┼──▶ réception ─▶ Prometheus ─▶ Grafana
vm-llm    collecteur prod     : machine et conteneurs (Ollama) ──────────┘   (port 9443)      central  └▶ Alertmanager
```

| Choix | Pourquoi |
|---|---|
| Les collecteurs **envoient**, le central ne lit jamais les autres VM | **Un seul port** entre les VM (9443). `backend-internal`, Keycloak, la porte 9102 et PostgreSQL restent fermés |
| Une réception nginx devant Prometheus | Une seule action possible : **envoyer** des mesures. Un mot de passe volé ne permet pas de lire |
| HTTPS avec un certificat **connu d'avance** | Personne ne peut se faire passer pour le central |
| Un collecteur **par environnement** ; celui de production lit aussi la machine | Secrets et réseaux séparés. Staging s'arrête avec son collecteur, la machine reste surveillée |
| Un mot de passe **par environnement** | Celui de staging fuit : on le change sans toucher à la production |
| Un **dossier système par environnement** (`cgroup_parent`) | cAdvisor voit tous les conteneurs de la VM : ce dossier dit s'ils sont à prod ou à staging. Lui donner le socket Docker reviendrait à lui donner les droits administrateur |
| Email seulement si la production est **touchée ou menacée** | Staging casse exprès pendant les tests. Ses alertes se lisent dans Grafana, tableau *Alertes* |
| Staging lu aussi souvent que la production, avec une **limite** (5 000 mesures par lecture) | Tests réalistes, et un bug de staging ne peut pas effacer l'historique de la production. Maximum constaté : 1 114 |

### L'étiquette `environment`

Posée sur chaque mesure. Les calculs et les graphiques se font **par environnement**, jamais mélangés.
Absente en dev et sur un seul serveur.

| Valeur | Sens |
|---|---|
| `prod` | Production, **et tout ce qui est commun** : machine, vm-llm, vm-monitoring |
| `staging` | Staging. Aucun email |
| `autre` | Conteneur de la VM rangé dans aucun des deux dossiers : étranger à IntelliOps, ou `cgroup_parent` oublié. Jamais compté comme « prod », sinon il cacherait une panne |

### Alertes

| Cas | Ce qui se passe |
|---|---|
| Un service de production s'arrête | Email, même si le même service tourne en staging sur la même VM |
| Un service de staging s'arrête | Visible dans Grafana, sans email |
| Disque plein à cause de staging | Email : la machine est commune |
| Staging éteint | Rien : c'est normal |
| Le collecteur de staging se bloque, mais staging tourne | `CollectorSilent` (staging), dans Grafana seulement : sans elle, staging paraîtrait éteint |
| Une VM muette (`CollectorSilent`) | Email en environ 3 minutes : VM éteinte, réseau coupé, mot de passe ou certificat refusé. Une seule alerte, pas une par conteneur |

Staging est « allumé » quand son collecteur envoie des mesures depuis 5 minutes. `AuditNotVerified` et
`NoEventsReceived` (vérifications quotidiennes) ne le concernent pas. Pour tester une alerte qui attend
10 minutes (`HttpSlow`), laisser staging allumé au moins 15 minutes.

### Fichiers

| Fichier | Rôle |
|---|---|
| `monitoring/collecteurs/{prod,staging}/*.yml` | Ce que lit chaque collecteur (mêmes cibles que `prometheus.yml`, vérifié) |
| `monitoring/compose/vm-*.yml` | Ajouts du monitoring à chaque VM, **après** `docker-compose.vm-*.yml` |
| `docker-compose.staging.yml` | En plus, en **dernier**, pour staging : seulement ce qui diffère de la prod (ici : pas de deuxième cAdvisor ni node-exporter) |
| `monitoring/prometheus/central.yml` | Prometheus central |
| `monitoring/reception/nginx.conf` | La réception |
| `monitoring/prometheus/attendus/vm.yml` | Conteneurs attendus, en production et en staging. À changer avec le nombre de copies |
| `scripts/monitoring-secrets.sh` | Crée et renouvelle mots de passe et certificat |
| `scripts/test-monitoring-vm.sh` | Vérifie l'assemblage de chaque VM (aussi en CI) |

```sh
# Production (sur vm-app)
docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.vm-app.yml -f monitoring/compose/vm-app.yml \
  -f infra/edge/compose/vm-app.yml up -d
# Staging (sur vm-app) : le meme assemblage, plus un fichier
docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.vm-app.yml -f monitoring/compose/vm-app.yml \
  -f infra/edge/compose/vm-app.yml -f docker-compose.staging.yml up -d
```

Le dev ne change pas. La production sur **un seul serveur** (`make prod`) non plus, sauf `monitoring-net` fermé (voir le début) : `INTELLIOPS_ENV` vide.

### Pour l'équipe infra

#### 1. Fichiers Compose, dans cet ordre

| VM | Projet | À ajouter après `docker-compose.vm-<vm>.yml` |
|---|---|---|
| app | partagé (portier HTTPS, à déployer **avant** les deux autres) | `infra/edge/compose/partage.yml` |
| app | prod | `monitoring/compose/vm-app.yml`, puis `infra/edge/compose/vm-app.yml` |
| app | staging | `monitoring/compose/vm-app.yml`, `infra/edge/compose/vm-app.yml`, puis `docker-compose.staging.yml` |
| data | prod | `monitoring/compose/vm-data.yml` |
| data | staging | `monitoring/compose/vm-data.yml`, puis `docker-compose.staging.yml` |
| llm | partagé | `monitoring/compose/vm-llm.yml` |
| monitoring | partagé | `monitoring/compose/vm-monitoring.yml` |

Le dossier `monitoring/` entier est copié dans **chaque** projet (chemins relatifs). Le projet
partagé de vm-app ne contient que le portier HTTPS (`https.md`) ; vm-data n'en a pas.

#### 2. Variables du `.env`

| Variable | Valeur |
|---|---|
| `INTELLIOPS_ENV` | `prod` ou `staging` ; projets partagés (llm, monitoring) : `prod`. **Nouvelle** |
| `MONITORING_IP` | IP privée de vm-monitoring. vm-app, vm-data, vm-llm |
| `RECEPTION_PORT` | Ne pas changer : les collecteurs envoient au port `9443` |
| `MONITORING_DB_PASSWORD` | Secret, différent en prod et en staging. Exigé sur toutes les VM (Compose lit tout le fichier) |
| `PROMETHEUS_CLIENT_SECRET` | Secret, différent en prod et en staging. Idem |
| `ALERT_SMTP_SMARTHOST`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` | Utilisées sur vm-monitoring. Exigées partout : même valeur |
| `ALERT_SMTP_USERNAME` | Si le serveur email demande un compte (avec le fichier `alertmanager/smtp_password`) |

#### 3. Fichiers secrets

Dans `secrets/`, à côté des fichiers Compose de **chaque projet**. Contenu exact, **sans retour à la ligne**.

| Fichier | app prod | app staging | data prod | data staging | llm | monitoring | Propriétaire | Droits |
|---|---|---|---|---|---|---|---|---|
| `collecteur/password-prod` | ✅ | | ✅ | | ✅ | | 65534 | 0400 |
| `collecteur/password-staging` | | ✅ | | ✅ | | | 65534 | 0400 |
| `prometheus_client_secret` (= `PROMETHEUS_CLIENT_SECRET` du même environnement) | ✅ | ✅ | | | | | 65534 | 0400 |
| `reception/reception.crt` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | root | 0444 |
| `reception/reception.key` | | | | | | ✅ | 101 | 0400 |
| `reception/htpasswd` (une ligne `prod`, une ligne `staging`) | | | | | | ✅ | 101 | 0400 |
| `grafana_admin_password` | | | | | | ✅ | 472 | 0400 |
| `alertmanager/smtp_password` (si compte email) | | | | | | ✅ | 65534 | 0400 |

Dossiers : `secrets/`, `collecteur/` et `reception/` en `0755` ; `alertmanager/` en `0700`, propriétaire
65534 (créé même vide). Docker garde l'ancien fichier tant que le conteneur n'est pas **recréé**.

`sh scripts/monitoring-secrets.sh <dossier>` crée les 5 premiers fichiers de collecte et de réception,
à mettre ensuite dans le coffre. `htpasswd` contient aussi l'empreinte de staging : vm-monitoring étant
déployée par la production, il va dans le coffre de **prod**.

#### 4. Pare-feu

| Flux | Action |
|---|---|
| vm-app, vm-data, vm-llm → vm-monitoring, TCP **9443** | Ouvrir |
| vm-monitoring → port 9100 des autres VM | Fermer |
| vm-monitoring → `agents_api` de vm-app | Fermer |
| vm-monitoring → Internet | Fermer, **sauf** vers le serveur email (port SMTP) et, si le SSO de Grafana est activé, vers Keycloak |

Aucun port de vm-app, vm-data ou vm-llm n'est ouvert à vm-monitoring. Les deux protections se
complètent : `monitoring-net` fermé décide **quel conteneur** peut sortir (Alertmanager, Grafana),
le pare-feu décide **vers où**.

#### 5. Renouvellement

| Quoi | Commande | Puis, dans cet ordre |
|---|---|---|
| Certificat (avant 825 jours) | `--renouveler certificat` | déposer `.crt` (tous les projets) et `.key`, recréer la réception, puis **tous** les collecteurs |
| Mot de passe de staging | `--renouveler staging` | déposer `password-staging` et `htpasswd`, recréer la réception, puis les collecteurs de staging |
| Mot de passe de production | `--renouveler prod` | pareil avec `password-prod` |

Entre les deux, les collecteurs gardent leurs mesures et les envoient ensuite.

#### 6. À vérifier sur les vraies VM

| Vérification | Attendu |
|---|---|
| `docker info --format '{{.CgroupDriver}}'` | `systemd` ou `cgroupfs`. **Seul `cgroupfs` a été testé** |
| `docker inspect -f '{{.HostConfig.CgroupParent}}' <conteneur>` | `intelliops-prod.slice` ou `intelliops-staging.slice` |
| Grafana, tableau *Conteneurs*, liste Environnement | `prod` et `staging`, aucun conteneur d'IntelliOps dans `autre` |
| Arrêter Qdrant de staging, puis de prod | Alerte dans Grafana pour les deux, email pour prod **seulement** |
| Éteindre staging | Aucune alerte |
| Depuis vm-monitoring | Aucun port des autres VM ne répond |

`scripts/verifier-compose-vm.sh` ne connaît pas encore ces services : y ajouter nos fichiers et les
services de monitoring de chaque VM (liste : `scripts/test-monitoring-vm.sh`).

### Limites

| Limite | Raison |
|---|---|
| Production d'une VM entièrement arrêtée : la machine n'est plus surveillée non plus | Le collecteur de production lit la machine. `CollectorSilent` prévient |
| Un mot de passe de collecteur volé permet d'envoyer de **fausses** mesures, même marquées « prod » | La réception vérifie qui envoie, pas le contenu. Il faut aussi être sur une VM autorisée par le pare-feu |
| Message « out-of-order samples » toutes les 15 s dans les logs des collecteurs | cAdvisor date lui-même ses mesures et renvoie parfois la même : doublon ignoré, rien n'est perdu |
| `TargetDown` peut apparaître au démarrage de staging, dans Grafana seulement | Keycloak met plusieurs minutes à créer sa base la première fois |
| Un logiciel qui inspecte le HTTPS entre les VM (antivirus, proxy) bloque les mesures | Voulu : seul notre certificat est accepté |
| Sur un seul serveur, Prometheus peut encore sortir | Il lit le backend, donc il est aussi sur `backend-net`, qui a une sortie. Sur plusieurs VM, le Prometheus central n'est que sur `monitoring-net` |

## Guide des responsables de production

Démarrage : `make prod` (`docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d`).
En production, tout le monitoring démarre avec le reste.

### 1. Avant le premier démarrage

| À faire | Où |
|---|---|
| Mot de passe du rôle PostgreSQL `monitoring` | `.env` : `MONITORING_DB_PASSWORD` (`make agent-secret`) |
| Secret du client Keycloak `intelliops-prometheus` (mesures métier) | `.env` : `PROMETHEUS_CLIENT_SECRET` (`make agent-secret`), **et la même valeur** dans le fichier `secrets/prometheus_client_secret` (commande dans `secrets/README.md`) |
| Mot de passe administrateur de Grafana | Fichier `secrets/grafana_admin_password` (`secrets/README.md`) |
| Serveur email des alertes, expéditeur, destinataires | `.env` : `ALERT_SMTP_SMARTHOST`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` |
| Compte email (si le serveur en demande un) | `.env` : `ALERT_SMTP_USERNAME` ; mot de passe dans `secrets/alertmanager/smtp_password` |
| Teams (optionnel) | Fichier `secrets/alertmanager/teams_webhook_url` : présent = alertes aussi sur Teams |
| Conservation (optionnel) | `.env` : `PROMETHEUS_RETENTION_TIME` (15d), `PROMETHEUS_RETENTION_SIZE` (5GB) : au plus 80 % de l'espace prévu |
| Keycloak **déjà démarré une fois** avant les mesures métier | Le royaume n'est importé qu'à la création de sa base : créer le client à la main, voir ci-dessous |
| Base déjà créée avant le monitoring | `make db-init` (crée le rôle `monitoring`) |

L'envoi des emails est chiffré (`ALERT_SMTP_REQUIRE_TLS=true`). Après le démarrage, vérifier
qu'un email arrive : la cible `agents` absente, ou un service arrêté 2 minutes, suffit.

**Client Keycloak à créer à la main** (seulement si Keycloak tournait déjà ; sans lui, les cibles
`backend-*` restent en erreur 401 et `TargetDown` sonne). Dans la console, royaume `intelliops`,
recopier ce que décrit `infra/keycloak/realm-intelliops.json` :

1. *Client scopes* : créer `metrics:read`, comme dans le fichier.
2. *Clients > Create client* : `intelliops-prometheus`, *Client authentication* activé,
   **seulement** *Service accounts roles* (pas de connexion par navigateur ni par mot de passe).
3. *Credentials* : mettre la même valeur que `PROMETHEUS_CLIENT_SECRET` du `.env`.
4. *Client scopes* du client : ajouter `metrics:read` en *Default*, retirer les autres.
5. *Client scopes > intelliops-prometheus-dedicated > Add mapper > By configuration > Audience* :
   *Included Custom Audience* = `intelliops-backend`, *Add to access token* activé. Sans lui, le
   backend refuse le jeton (401). Dans l'onglet *Scope*, désactiver *Full scope allowed*.
6. Vérifier : les cibles `backend-internal` et `backend-public` passent à `UP` en 2 minutes.

### 2. Accès à Grafana

Grafana écoute sur `127.0.0.1:3000` : invisible depuis le réseau. Choisir le chemin :

| Méthode | Réglage |
|---|---|
| Tunnel SSH | Rien. Sur son poste : `ssh -L 3000:localhost:3000 serveur`, puis http://localhost:3000 |
| Proxy HTTPS de l'entreprise (Nginx, Traefik) sur le serveur | Le proxy appelle `http://127.0.0.1:3000`. `.env` : `GRAFANA_ROOT_URL=https://monitoring.entreprise.com/`, `GRAFANA_COOKIE_SECURE=true` |
| VPN ou réseau interne | `.env` : `GRAFANA_BIND=<adresse du serveur sur le VPN>` (par exemple `10.8.0.1`) |

**Jamais `GRAFANA_BIND=0.0.0.0` sans proxy HTTPS devant** : Grafana serait visible de tout le
réseau, mot de passe en clair.

### 3. Comptes et rôles

Grafana fournit 3 rôles :

| Rôle | Peut | Pour |
|---|---|---|
| Viewer | Regarder les tableaux de bord | Ceux qui suivent l'état (direction, chef de projet) |
| Editor | Regarder et **explorer** les données pour enquêter | L'équipe d'exploitation |
| Admin | Tout, dont créer des comptes et changer les rôles | **1 ou 2 personnes**, et seulement pour gérer les comptes |

Règles : un compte par personne, jamais de compte partagé ; supprimer (ou désactiver) le compte
de quelqu'un qui part ; un autre nom que `admin` pour l'administrateur (`GRAFANA_ADMIN_USER`).
Un nouveau compte reçoit le rôle Viewer par défaut ; mots de passe forts obligatoires.

**Comptes d'IntelliOps** : écrits dans `monitoring/grafana/comptes.txt` (identifiant et rôle),
appliqués par un script, sur vm-monitoring (ou le serveur), Grafana démarré :

| Compte | Rôle |
|---|---|
| `fatine`, `rania` | Admin |
| `aya`, `yasmina` | Viewer |

```sh
sh scripts/grafana-comptes.sh                   # cree les comptes manquants, applique les roles
sh scripts/grafana-comptes.sh --desactiver NOM  # depart : desactive le compte, ferme ses sessions
```

| Étape | Détail |
|---|---|
| Nouveau compte | Mot de passe aléatoire dans `secrets/grafana/comptes/<nom>`, lisible par vous seul, **jamais affiché** |
| Le remettre | En main propre ou par tunnel SSH (`scp`), **jamais par email ni message** |
| Première connexion | La personne change son mot de passe (*Profil > Change password*), puis on efface son fichier |
| Changer un rôle | Modifier `comptes.txt`, relancer le script. Un compte existant ne change pas, sauf son rôle |
| Compte hors liste | Signalé par le script, jamais supprimé tout seul |

Le script passe par l'API de Grafana **depuis son conteneur** : le mot de passe admin ne le
quitte jamais. Le compte `admin` n'est plus utilisé au quotidien : il sert en cas d'urgence
(plus aucun Admin ne peut entrer), mot de passe dans le coffre.

**Avec le SSO de l'entreprise cliente** (son annuaire : Azure AD, son propre Keycloak...) : remplir `GRAFANA_OAUTH_*` dans `.env`
(`GRAFANA_OAUTH_ENABLED=true`, identifiant et secret du client, adresses d'autorisation, de
jeton et d'informations utilisateur). Les rôles viennent des groupes de l'annuaire :

| Groupe | Rôle |
|---|---|
| `monitoring-admins` | Admin |
| `monitoring-editors` | Editor |
| `monitoring-viewers` | Viewer |
| Aucun de ces groupes | **Accès refusé** (mode strict) |

Autres noms de groupes : `GRAFANA_OAUTH_ROLE_ATTRIBUTE_PATH`. Avec le SSO, quelqu'un qui
quitte l'entreprise perd aussi l'accès à Grafana.

**Pas le Keycloak d'IntelliOps** : il ne délivre que les jetons des agents et de Prometheus
(ADR 0004), et reste invisible depuis les navigateurs. L'ouvrir aux personnes exposerait le
serveur qui décide quels agents peuvent agir.

**Mot de passe administrateur** : lu au **premier** démarrage seulement. Le changer ensuite dans
`.env` ou le fichier ne fait rien :

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec grafana \
  grafana cli admin reset-admin-password '<nouveau mot de passe>'
```

### 4. Alertes

- Seuils : `monitoring/prometheus/rules/alerts.yml` et `rules-prod/production.yml` (puis
  `make test-monitoring`).
- **Nombre de conteneurs attendus** : `monitoring/prometheus/attendus/` (`serveur-unique.yml` ou `vm.yml`). À changer si un service
  passe à plusieurs copies, ou n'est pas installé (sinon `ContainerMissing` se tait ou sonne à tort).
- Mise à jour de l'application : un service arrêté plus de 3 minutes déclenche `ContainerMissing`.
  Prévenir l'équipe, ou créer un silence dans Alertmanager avant.
- `AuditLogAltered` : ne rien effacer. `docker compose ... exec backend php artisan audit:verify`
  donne les lignes en cause ; prévenir le responsable de la sécurité.
- Sentinelle : pour être prévenu si la chaîne d'alerte elle-même tombe, mettre l'adresse d'un
  service de surveillance externe dans `secrets/alertmanager/watchdog_url` (il reçoit la
  sentinelle toutes les 5 minutes et prévient quand elle s'arrête).
- Organisation : qui reçoit, qui est d'astreinte, qui répare.

### 5. Tableaux de bord et données

- Les tableaux de bord du dossier *IntelliOps* sont verrouillés et mis à jour par le projet.
  Créer les siens dans un **autre dossier** : ils sont alors stockés dans le volume
  `grafana_data`, à sauvegarder (ou exporter en JSON).
- Les mesures de Prometheus ne sont pas sauvegardées : c'est un historique technique pour réagir
  maintenant. Ce qu'il faut garder (incidents, journal d'audit) est dans PostgreSQL, **sauvegardé
  en continu hors du serveur**, chiffré, avec un test de restauration chaque semaine
  (`sauvegardes.md`). La base de Keycloak n'est pas sauvegardée : elle se recrée au démarrage.
  Si vous voulez quand même garder l'historique des mesures :

  | Option | Comment |
  |---|---|
  | Sauvegarde du volume | Sauvegarder le volume `prometheus_data` avec vos outils habituels (Prometheus arrêté, ou instantané du disque) |
  | Base séparée, longue durée | Ajouter un bloc `remote_write` dans `monitoring/prometheus/prometheus.yml` vers une base faite pour les mesures (VictoriaMetrics, Grafana Mimir, Thanos). **Jamais** la base PostgreSQL de l'application : des milliers d'écritures par minute la ralentiraient. Chiffrer (`https`) si elle est sur un autre serveur |

- Réseau du serveur et réseau par conteneur : non mesurés, exprès. Il faudrait ouvrir le port de
  node-exporter sur toutes les adresses du serveur (`network_mode: host`), ou donner à cAdvisor la
  vue sur tous les processus (`pid: host`), donc sur leurs mots de passe. Surveillez le réseau du
  serveur avec vos outils habituels.
