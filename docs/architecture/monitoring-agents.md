# Monitoring des agents IA : propositions pour l'équipe IA

> Note de l'équipe DevSecOps. **Ce sont des propositions** : le code des agents (`agents/`)
> appartient à l'équipe IA, qui décide quoi mesurer et comment. Nous ne modifions pas ce code.
> Contexte général : `docs/architecture/monitoring.md`.

## Pourquoi

Prometheus et Grafana surveillent déjà la plateforme : conteneurs, base de données, backend
(requêtes HTTP), activité de l'application (événements, incidents, notifications). Il manque
**l'intérieur des agents** : combien d'événements ils traitent, combien de temps prend une
analyse, si le LLM répond, combien d'erreurs.

Avec ces mesures, nous ajouterons un tableau de bord « Agents » et des alertes (par exemple « le
LLM ne répond plus » ou « l'analyse prend trop de temps »).

## Situation actuelle

| Élément | État |
|---|---|
| `agents-api` | Expose `/metrics/` (`prometheus_client`, `app/main.py`), lu par Prometheus toutes les 15 s. **Seulement les mesures par défaut de Python** (mémoire, processeur, ramasse-miettes) : rien de propre aux agents |
| `agents-worker` | **Non mesuré** : aucune adresse `/metrics`, Prometheus ne le lit pas. C'est pourtant lui qui fait le travail (`python -m app.worker`) |

Ce que nous voyons déjà sans vous, depuis le backend :

| Déjà visible | D'où |
|---|---|
| Événements reçus, par source et par étape ; tentatives d'injection | Mesures métier du backend |
| Incidents, analyses RULE / LLM, approbations, notifications | Mesures métier du backend |
| Appels des agents vers le backend : nombre, durée, erreurs | Requêtes HTTP de `backend-internal` |
| Agents refusés faute de droit | Journal d'audit (`AGENT_SCOPE_DENIED`) |

## Mesures proposées

Noms à préfixer par `intelliops_agent_`. À adapter à votre code : prenez ce qui est utile.

| Mesure | Type | Étiquettes | Répond à |
|---|---|---|---|
| `intelliops_agent_events_processed_total` | Counter | `agent` (`extraction`, `analysis`, `notification`), `result` (`ok`, `ignored`, `error`) | Combien d'événements chaque agent traite, et combien échouent ? |
| `intelliops_agent_processing_seconds` | Histogram | `agent` | Combien de temps prend le traitement d'un événement ? |
| `intelliops_agent_llm_requests_total` | Counter | `provider` (`OLLAMA`, `OPENAI`), `result` (`ok`, `error`, `timeout`) | Le LLM répond-il ? |
| `intelliops_agent_llm_request_seconds` | Histogram | `provider` | Combien de temps prend un appel au LLM ? |
| `intelliops_agent_llm_tokens_total` | Counter | `provider`, `direction` (`input`, `output`) | Consommation du LLM (coût avec OpenAI) |
| `intelliops_agent_rag_requests_total` | Counter | `result` (`ok`, `error`) | Qdrant répond-il ? |
| `intelliops_agent_backend_requests_total` | Counter | `route` (nom fixe, ex. `events`), `status` (`2xx`, `4xx`, `5xx`) | Les envois vers le backend réussissent-ils ? |
| `intelliops_agent_queue_size` | Gauge | `queue` (nom fixe) | Du travail s'accumule-t-il (inbox / outbox) ? |
| `intelliops_agent_source_last_success_timestamp_seconds` | Gauge | `source_type` (`GITLAB`, `ZAP`...) | Quand la collecte a-t-elle réussi à **joindre** chaque source pour la dernière fois ? |

La dernière est la plus utile pour nous. Côté backend, nous voyons seulement la date du dernier
événement reçu : une source qui n'envoie rien peut être en panne **ou** simplement calme (aucun commit).
Seul l'agent 1 sait faire la différence : il met cette date à jour à chaque connexion réussie, même
sans nouvel événement. Nous pourrons alors alerter source par source. Pour une source qui envoie
elle-même ses données (webhook), ne pas remplir la mesure.

Paliers proposés pour les histogrammes du LLM : `0.5, 1, 2.5, 5, 10, 30, 60, 120` secondes
(un appel au LLM local peut prendre longtemps).

## Règles à respecter (sécurité)

Les mesures sont lues par les responsables de production, gardées 15 jours et parfois envoyées
ailleurs. Elles ne doivent **jamais** contenir de donnée sensible.

| Règle | Exemple |
|---|---|
| Étiquettes = **petites listes de valeurs fixes** | `agent="analysis"` oui ; `event_id="4521"` **non** (une série par événement : Prometheus explose) |
| **Jamais** de texte | Ni message d'événement, ni prompt, ni réponse du LLM, ni message d'erreur complet |
| **Jamais** de donnée personnelle ni de secret | Ni e-mail de destinataire, ni nom, ni IP, ni clé d'API, ni jeton |
| Erreurs : une **catégorie** | `result="timeout"`, pas le texte de l'exception (qui peut contenir une adresse ou une clé) |
| Noms en `snake_case`, unités dans le nom | `_seconds`, `_total`, `_bytes` |

## Le cas de `agents-worker`

Prometheus doit pouvoir le lire. Deux pistes, à vous de choisir :

| Piste | Principe | Point d'attention |
|---|---|---|
| A. Petit serveur de mesures dans le worker | `prometheus_client.start_http_server(9101)` au démarrage du worker | Un seul processus : simple. **Jamais** de port publié sur la machine (réseau `backend-net` seulement) |
| B. Mesures du worker déposées ailleurs | Plusieurs processus : mode multiprocessus de `prometheus_client` (`PROMETHEUS_MULTIPROC_DIR`) | Plus complexe, utile seulement si le worker lance plusieurs processus |

Dites-nous le port et l'adresse choisis : nous ajoutons la cible dans
`monitoring/prometheus/prometheus.yml` et le tableau de bord. Si les mesures doivent être
protégées comme celles du backend (jeton Keycloak, client `intelliops-prometheus`), nous pouvons
en parler ensemble.

## Ce que nous ferons ensuite

1. Ajouter la cible `agents-worker` dans Prometheus.
2. Créer le tableau de bord « Agents » (dossier *IntelliOps* de Grafana).
3. Proposer des alertes (LLM injoignable, analyse trop lente, erreurs en hausse), avec leurs tests.
