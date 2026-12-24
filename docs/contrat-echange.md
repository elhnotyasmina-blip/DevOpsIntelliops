# Contrat d'échange entre les agents et le backend

Ce document définit comment les trois agents Python et le backend Laravel échangent des données. Il est en cours de reconstruction : cette première partie fixe les **règles communes**, que toutes les structures ajoutées ensuite devront respecter.

Toute évolution du contrat passe par une Merge Request relue par l'équipe backend **et** l'équipe IA.

## 1. Source de vérité

- Ce document **décrit** les échanges entre les agents et le backend. Ce n'est pas lui qui décide des champs : l'équipe IA les ajoute dans son contrat (`agents/app/contracts/`), puis ce document est mis à jour pour les décrire.
- **Étape suivante** : chaque structure aura un schéma JSON et des exemples dans un dossier `contracts/` à la racine du dépôt. Les tests des agents (pytest) et du backend (PHPUnit) les vérifieront dans la CI : une incompatibilité entre les deux côtés fera échouer le pipeline.

## 2. Champs présents dans chaque message

| Champ | Rôle | Règle |
|---|---|---|
| `schema_version` | Version du format du message | Texte, par exemple `"1.0"`. Une version inconnue est **refusée**, jamais lue « au mieux » |
| `id` | Identifiant unique du message, créé par **l'agent qui l'envoie** | UUID. Un message renvoyé (après une coupure réseau, par exemple) garde le **même** `id`. Le backend le stocke dans sa colonne `external_id` |
| `trace_id` | Numéro de suivi d'un problème de bout en bout | Créé par l'agent 1, puis **recopié tel quel** dans chaque message qui en découle. Il permet de retrouver tout le parcours : événement → incident → notification |

## 3. Écriture

| Élément | Règle | Exemples |
|---|---|---|
| Format | JSON, encodage UTF-8 | |
| Noms de champs | `snake_case` (minuscules, mots séparés par `_`) | `event_type`, `probable_cause`, `sent_at` |
| Valeurs fixes (énumérations) | **MAJUSCULES**, mots séparés par `_`, en respectant la casse : toute autre valeur est refusée | `PRODUCTION`, `PIPELINE_FAILURE`, `PENDING` |
| Mots dans les valeurs | Mots complets, pas d'abréviation | `DEVELOPMENT` (et non `DEV`) |
| Dates | ISO 8601 en UTC, terminées par `Z` | `2026-10-05T10:02:11Z` |

## 4. Authentification

Décision et alternatives écartées : ADR 0004 (`docs/adr/0004-authentification-agents-keycloak.md`). Fonctionnement détaillé et procédures : `docs/architecture/keycloak.md`.

### Où appeler

- Les agents appellent uniquement l'API du backend, jamais sa base de données.
- Adresse : **`http://backend-internal:8080/api/v1/internal/...`** (variable `BACKEND_API_URL`, fournie par Docker Compose). Ce conteneur n'existe que sur le réseau interne `backend-net` : le frontend et Internet ne peuvent pas le joindre, et le backend public ne connaît pas ces routes (`404`).

### Avec quel jeton

Chaque appel porte un **jeton d'accès (JWT) délivré par Keycloak**, dans l'en-tête `Authorization: Bearer <jeton>`.

| Étape | Détail |
|---|---|
| Obtenir un jeton | `POST` vers `KEYCLOAK_TOKEN_URL` (fournie par Compose), corps `application/x-www-form-urlencoded` : `grant_type=client_credentials`, puis l'identifiant et le secret **de l'agent qui appelle** (tableau « Identités et droits » ci-dessous) |
| Durée de vie | 5 minutes. Garder le jeton et le **réutiliser**, puis en redemander un environ 30 secondes avant son expiration (champ `expires_in` de la réponse) |
| Si le backend répond `401` | Redemander un jeton **une seule fois** et réessayer ; si le `401` persiste, c'est un problème de configuration : ne pas insister |

Le jeton n'est jamais écrit dans les logs, ni par les agents ni par le backend.

### Ce que le backend vérifie

Algorithme `RS256` uniquement, signature (clés publiques de Keycloak), expiration, émetteur (`iss`), destinataire `intelliops-backend` (`aud`), client autorisé (`azp`, une des identités ci-dessous), jeton d'accès (`typ` = `Bearer`), puis le **droit exigé par la route** (claim `scope`).

### Identités et droits

**Une identité Keycloak par agent**, chacune avec ses seuls droits (moindre privilège). Le journal d'audit sait ainsi exactement **quel agent** a envoyé chaque message, et un agent ne peut jamais faire le travail d'un autre (`403`). Droits déduits du diagramme de séquence général (numéros des étapes entre parenthèses).

| Identité (`client_id`) | Variables Compose | Droits | Pour quoi |
|---|---|---|---|
| `intelliops-agent-extraction` (agent 1) | `AGENT_EXTRACTION_CLIENT_ID`, `AGENT_EXTRACTION_SECRET` | `events:write` | Envoyer un événement normalisé (4) |
| `intelliops-agent-analysis` (agent 2) | `AGENT_ANALYSIS_CLIENT_ID`, `AGENT_ANALYSIS_SECRET` | `events:ignore`, `incidents:write`, `settings:read` | Signaler un événement écarté (7, 8) ; envoyer l'incident et son analyse, y compris l'escalade vers un humain (18, 19) ; lire le fournisseur du LLM choisi par l'administrateur (section 11) |
| `intelliops-agent-notification` (agent 3) | `AGENT_NOTIFICATION_CLIENT_ID`, `AGENT_NOTIFICATION_SECRET` | `recipients:read`, `notifications:write` | Savoir qui prévenir (21) ; historiser chaque notification (24, 36-37, 41-42) |
| `intelliops-orchestrator` (orchestrateur LangGraph) | `ORCHESTRATOR_CLIENT_ID`, `ORCHESTRATOR_SECRET` | `approvals:write`, `actions:report` | Demander une validation humaine (30) ; résultat d'une action automatique ou approuvée (28, 35) |

| Droit | Route | État |
|---|---|---|
| `events:write` | `POST /api/v1/internal/events` | En cours de développement |
| `events:ignore` | `POST /api/v1/internal/events/{id}/ignored` | À venir |
| `incidents:write` | `POST /api/v1/internal/incidents` (message A) | À venir |
| `settings:read` | `GET /api/v1/internal/settings/llm` (section 11) | ✅ Fait |
| `recipients:read` | `GET /api/v1/internal/incidents/{id}/recipients` (message E) | À venir |
| `notifications:write` | `POST /api/v1/internal/notifications` (message F) | À venir |
| `approvals:write` | `POST /api/v1/internal/approvals` (message B) | À venir |
| `actions:report` | `POST /api/v1/internal/actions` (message D, élargi aux actions automatiques) | À venir |

**Aucun agent** ne peut décider d'une approbation (réservé à un humain du rôle responsable), changer un statut, ni gérer les utilisateurs, les sources ou les règles : ces routes ne sont pas sur `backend-internal`.

**Pas de droit vers le backend, mais à prévoir :**
- **Message C** (décision humaine, étapes 31 et 39) : c'est le **backend** qui appelle l'orchestrateur. L'API des agents devra vérifier un jeton du client `intelliops-backend` avec le droit `decisions:write`. À ajouter avec le message C.
- **Sources → agent 1** (étape 1) : les outils (GitLab, Jenkins, Alertmanager…) ne savent pas demander un jeton Keycloak. La porte de l'agent 1 vérifie une signature ou un jeton propre à chaque source ([ADR 0006](adr/0006-securite-webhooks-sources.md)).

**Limite connue (V1)** : les quatre identités tournent dans le même service Python, donc leurs secrets sont dans le même conteneur. La séparation protège contre les erreurs et les dérives d'un agent, et donne une traçabilité exacte ; la séparation complète viendra avec les services séparés de la V2.

| Code | Signification |
|---|---|
| `401` | Jeton absent, invalide ou expiré |
| `403` | Jeton valide, mais sans le droit exigé par la route |

Un jeton d'utilisateur du tableau de bord (session Sanctum) ne donne jamais accès à ces routes.

### Traçabilité

Chaque message reçu est enregistré dans le journal d'audit avec l'acteur `agent` et l'identité authentifiée (`intelliops-agent-extraction`, `intelliops-orchestrator`…), jamais une valeur envoyée par l'agent, ainsi que le `trace_id` du message. Les agents n'écrivent jamais dans le journal eux-mêmes : c'est le backend qui audite chaque message reçu, et chaque décision humaine au moment où elle est prise. Le rôle PostgreSQL `agents` n'a d'ailleurs **aucun droit** sur le schéma `audit`.

- Un agent reconnu qui appelle une route sans en avoir le droit (`403`) est tracé (`AGENT_SCOPE_DENIED`) : c'est le signe d'un bug ou d'un agent piégé.
- Un appel sans jeton valide (`401`) n'est pas tracé dans le journal (seulement dans les logs) : n'importe qui peut en provoquer des milliers.
- Pas de message accepté sans trace : si l'écriture dans le journal échoue, le backend répond `500` et l'agent réessaie (boîte d'envoi, section 5).

- Les étapes **internes** des agents et de l'orchestrateur (nœuds LangGraph, appels au LLM, nouvelles tentatives) ne vont pas dans ce journal : l'équipe IA les garde dans ses propres traces, **avec le `trace_id` du message**. C'est ce `trace_id`, présent dans chaque ligne d'audit d'un agent, qui relie une action visible par l'administrateur à tout le raisonnement qui l'a produite.

Noms des actions et règles : [`docs/architecture/audit.md`](architecture/audit.md).

## 5. Réponses du backend

Le même message peut arriver plusieurs fois : l'agent renvoie quand il n'est pas sûr que le premier envoi a réussi. Le backend répond donc toujours de la même façon :

| Code | Cas | Ce que fait l'agent |
|---|---|---|
| `201` | Message nouveau, enregistré | Rien, c'est bon |
| `200` | Message **déjà reçu** (même `id`, même contenu) : rien n'est créé en double | Rien, c'est bon |
| `409` | Même `id` mais **contenu différent** | Ne réessaie pas : c'est une anomalie à signaler |
| `422` | Message invalide : champ manquant, valeur hors liste… | Ne réessaie pas : le message restera invalide |
| `401` | Jeton absent ou invalide | Ne réessaie pas : problème de configuration |
| `5xx` ou pas de réponse | Erreur du backend ou du réseau | Réessaie plus tard, avec le **même** `id` |

Le corps d'une réponse `422` indique, pour chaque erreur, le **champ** et la **raison**, mais **jamais la valeur reçue** : elle pourrait contenir un secret mal masqué.

```json
{
  "message": "Message invalide.",
  "errors": {
    "severity": ["La valeur n'est pas dans la liste autorisée."]
  }
}
```

### Backend indisponible

Un agent ne perd jamais un message, même si le backend est en panne ou arrêté :

1. Il enregistre le message dans sa **boîte d'envoi** (une table de son schéma `agents`) **avant** de l'envoyer. Le message survit ainsi à un redémarrage de l'agent.
2. Il ne le retire de la boîte d'envoi qu'après une réponse `200` ou `201`.
3. En cas de `5xx` ou sans réponse, il réessaie avec le **même** `id`, en espaçant les essais (1 s, 2 s, 4 s… jusqu'à un délai maximum).
4. Après un `409` ou un `422`, il ne réessaie pas : il garde le message comme **rejeté**, avec la raison, pour qu'un humain l'examine.
5. Si les messages en attente s'accumulent, il le signale, par exemple avec la métrique Prometheus `intelliops_outbox_pending`.

**Limite** : la boîte d'envoi est dans le même serveur PostgreSQL que la base du backend. Si PostgreSQL lui-même est en panne, l'agent ne peut rien conserver : il répond alors par une erreur aux sources qui envoient des webhooks. Alertmanager réessaie ; la documentation de GitLab ne décrit qu'un renvoi **manuel** (« Resend Request »).

## 6. Statuts

Les agents envoient des **faits** ; seul le backend change les **statuts de traitement** (par exemple, faire passer un événement de « reçu » à « analysé » puis à « notifié »).

Un agent n'envoie donc jamais un statut de traitement. S'il en envoie un, la valeur est ignorée.

## 7. Évolution

- On **ajoute** des champs facultatifs sans changer de version.
- On ne retire ni ne renomme jamais un champ sans changer `schema_version`.

## 8. Événement (agent 1 → backend) : décisions

### Source

- L'agent 1 désigne la source par son **type** : `"source": "DOCKER"`. Il n'envoie **jamais** le numéro (`id`) de la table `sources` du backend : ce numéro change d'une base à l'autre (poste de chacun, serveur de démo).
- C'est le backend qui retrouve la ligne correspondante dans sa table `sources`.
- **Une seule source par type** (V1) : il ne peut pas exister deux sources `GITLAB`. La base de données l'impose.
- **Source désactivée** : un admin peut désactiver une source sans la supprimer (les anciens événements y restent rattachés). Un événement venant d'une source désactivée est refusé (`422`, erreur sur le champ `source`).
- **Plus tard**, si l'équipe surveille plusieurs outils du même type (deux GitLab, par exemple) : ajout d'un champ facultatif `source_name`. Évolution compatible : sans ce champ, le backend cherche par le type comme avant.

### Composant

- `component` contient l'identifiant d'un composant du **catalogue** (`agents/app/catalogue/components.yaml`) : minuscules, chiffres et tirets, par exemple `backend` ou `postgres`.
- Si le nom reçu de la source n'est pas dans le catalogue, l'agent 1 met **`"component": "UNKNOWN"`**. La valeur n'est jamais devinée.
- Dans ce cas, l'agent 1 garde le **nom reçu de la source** dans `payload.component_raw`. Sans lui, l'équipe prévenue ne saurait pas de quel conteneur ou service il s'agit. Ces noms indiquent aussi quels composants ajouter au catalogue.

```json
{
  "component": "UNKNOWN",
  "payload": { "component_raw": "payment-service" }
}
```

### Ce que fait l'agent 2 avec un composant `UNKNOWN`

| Question | Règle |
|---|---|
| Quel type d'incident, donc quelle équipe prévenir ? | 1. D'abord le type d'événement : `PIPELINE_FAILURE` → `PIPELINE` ; `VULNERABILITY` ou `SECURITY_FINDING` → `VULNERABILITY`. 2. Sinon le `incident_type` du composant dans le catalogue. 3. Si le composant est `UNKNOWN` → **`INFRASTRUCTURE`** |
| Peut-on regrouper deux événements `UNKNOWN` dans le même incident ? | **Non, jamais**. Deux événements `UNKNOWN` peuvent concerner deux services sans rapport : chaque événement `UNKNOWN` donne son propre incident |

## 9. Agent 2 (proposition du backend, à compléter par l'équipe IA)

> ⚠️ **Pour les membres responsables des agents.** Cette section est une **base de départ** proposée par l'équipe backend, à partir du dossier d'architecture. Les champs de l'analyse, de la demande d'approbation et du résultat d'une action relèvent de **votre décision** : c'est vous qui savez ce que l'agent 2 produit et ce dont il a besoin. **Enrichissez-les** (champs à ajouter, à préciser, valeurs d'énumérations, longueurs maximales…) dans votre contrat (`agents/app/contracts/`) ; cette section sera ensuite mise à jour pour les décrire. Seule contrainte : respecter les règles communes (sections 1 à 7).
>
> **Côté backend** : à ce jour, tous les champs nécessaires ne sont pas encore décidés. Le backend les ajoutera donc plus tard (colonnes, statuts, validation), **après votre décision**, une fois que vous les aurez ajoutés dans votre contrat (`agents/app/contracts/`), **en parallèle** avec le développement des API nécessaires.

### Message A : analyse d'un incident (agent 2 → backend)

`POST /api/v1/internal/incidents`

> **Décidé par l'équipe IA** (contrat 1.1, 21 décembre 2026). La référence est le contrat du code : `agents/app/contracts/analyse.py`, son schéma JSON `agents/app/contracts/schemas/analyse.v1.json` et ses exemples dans `agents/app/contracts/schemas/exemples/`. **En cas d'écart avec cette section, le schéma fait foi.** Les raisons des choix sont dans l'ADR 0004.

Le message est **une analyse complète** d'un incident, jamais un simple changement. Une analyse envoyée n'est jamais modifiée : quand l'agent 2 en sait plus, il envoie une **nouvelle version** du même incident.

```json
{
  "schema_version": "1.1",
  "incident_id": "17a708cb-0f5c-4137-8834-938cda794484",
  "version": 2,
  "created_at": "2026-12-21T01:18:20Z",
  "trace_id": "trace-backend-down-0940",
  "config_version": 1,
  "title": "Service indisponible sur backend (PRODUCTION)",
  "type": "BACKEND",
  "environment": "PRODUCTION",
  "components": ["backend"],
  "event_ids": ["8a1d4c2e-5b7f-4e9a-8c3d-1f2e3a4b5c6d"],
  "stats": {
    "events_count": 1,
    "first_seen": "2026-12-16T09:40:00Z",
    "last_seen": "2026-12-16T09:40:00Z"
  },
  "criticality": "CRITICAL",
  "source_severity": "HIGH",
  "criticality_reasons": [
    { "factor": "production", "effect": 1 },
    { "factor": "composant_critique", "effect": 1 },
    { "factor": "plafond", "effect": -1 }
  ],
  "analysis_status": "COMPLETE",
  "method": "LLM",
  "summary": "1 événement depuis le 2026-12-16 09:40 UTC, criticité CRITICAL. Analyse par le LLM terminée.",
  "probable_cause": "Mémoire épuisée dans le backend : le processus php-fpm a été tué, d'où le 502 du health check.",
  "evidence": [
    "Allowed memory size of 134217728 bytes exhausted (tried to allocate 20480 bytes)",
    "php-fpm: child 41 exited on signal 9 (SIGKILL)",
    "nginx: \"GET /api/health\" 502"
  ],
  "confidence": 0.95,
  "human_review_required": false,
  "recommended_action": {
    "action_id": "get_container_state",
    "target": "backend",
    "justification": "Vérifier OOMKilled, le code de sortie et la limite mémoire avant d'ajuster la configuration.",
    "risk": "LOW",
    "requires_approval": false
  },
  "rag_sources": [
    { "document": "conteneur_oom", "document_version": 2, "section": "Remediations", "score": 0.66 },
    { "document": "conteneur_oom", "document_version": 2, "section": "Checks", "score": 0.64 }
  ],
  "rag_status": "USED",
  "llm_meta": { "provider": "openai", "model": "openai/gpt-oss-120b", "attempts": 1 },
  "changes_from_previous": ["ACTION"]
}
```

#### Identité et versions

- `incident_id` : UUID créé par l'agent 2. C'est lui qui regroupe les événements et décide qu'un incident existe.
- `version` : 1, 2… Le couple (`incident_id`, `version`) identifie une analyse.
- La version 1 est **soit `PRELIMINARY`** (premier avis par règles, envoyé tout de suite pour un incident HIGH ou CRITICAL, en attendant le LLM), **soit déjà finale**. Une version 2 ne suit qu'une version `PRELIMINARY`.
- `changes_from_previous` : absent en version 1 ; à partir de la version 2, liste de ce qui a changé (vide si rien) : `CRITICALITY`, `ACTION`, `APPROVAL`.
- `schema_version` : `"1.1"`. `config_version` : version de la configuration (règles, catalogues) utilisée pour l'analyse. `trace_id` : recopié de l'événement.

#### Incident

- `title` (200 caractères au plus), `type` (les 6 types), `environment`.
- `components` : 1 à 10, chacun un `id` du catalogue ou `UNKNOWN` (section 8).
- `event_ids` : 1 à 10, les événements les plus récents de l'incident.
- `stats` : `events_count`, `first_seen`, `last_seen`.
- **Nouvel événement lié à un incident existant** : l'agent 2 envoie une nouvelle version avec le **même** `incident_id`, des `event_ids` et des `stats` à jour. Le backend ajoute les nouveaux événements à l'incident existant au lieu d'en créer un autre.

#### Criticité

- `criticality` : `LOW`, `MEDIUM`, `HIGH` ou `CRITICAL`. `INFO` n'existe pas ici : un incident retenu est un vrai problème.
- `source_severity` : la gravité d'origine de l'événement.
- `criticality_reasons` : explique le calcul. Chaque raison a un `factor` (code) et un `effect` (de −3 à +3). On part de `source_severity`, on ajoute les effets, on obtient `criticality`. Codes actuels :

| `factor` | Signification |
|---|---|
| `production` | l'incident touche la production |
| `composant_critique` | si ce composant tombe, le service s'arrête pour les utilisateurs |
| `persistance` | le même problème s'est répété plus de 10 fois |
| `kev` | vulnérabilité activement exploitée (liste KEV) |
| `plafond` | ramène le total à `CRITICAL`, le maximum |
| `maintien_incident` | la criticité d'un incident ouvert ne redescend pas |

- La criticité d'une version n'est jamais inférieure à celle de la précédente : seul un humain peut la baisser.

#### Analyse

- `analysis_status` :

| Valeur | Signification |
|---|---|
| `PRELIMINARY` | premier avis par règles, la suite arrive |
| `COMPLETE` | analyse terminée |
| `INCOMPLETE` | pas de cause trouvée, ou analyse interrompue : jamais d'action, revue humaine obligatoire |
| `DEGRADED` | le LLM a échoué : repli sur les règles (`method` = `RULE`, `llm_meta.failure_cause` rempli), revue humaine obligatoire |

- `method` : `RULE` ou `LLM`. Un repli après un échec du LLM s'écrit `DEGRADED` avec `RULE` (il n'y a pas de valeur `FALLBACK`).
- `summary` (2000 caractères au plus) ; `probable_cause` (1000 au plus, facultatif).
- `evidence` : extraits recopiés des données réellement lues (logs, état d'un conteneur…), vérifiés par l'agent 2. Jamais tirés de la documentation.
- `confidence` : de 0 à 1, **calculée par l'agent 2** à partir des preuves vérifiées (ce n'est pas l'avis du LLM). Obligatoire si `method` = `LLM`. Au plus 0,5 pour une analyse `INCOMPLETE`.
- `human_review_required` : un humain doit vérifier **l'analyse** (confiance sous le seuil, action à approuver, `DEGRADED` ou `INCOMPLETE`).

#### Action proposée

- `recommended_action` (facultative) : `action_id` (catalogue fermé des actions), `target` (composant), `justification`, `risk`, `requires_approval`.
- **Proposée ne veut pas dire exécutée** : l'exécution passe par la demande d'approbation (message B).
- `requires_approval` porte sur **l'action** (il vient du catalogue) ; `human_review_required` porte sur **la fiabilité de l'analyse**. Les deux sont indépendants. Une action de risque `HIGH` ou `CRITICAL` exige toujours une approbation.
- `unverified_suggestion` (facultatif, 200 caractères au plus) : une idée du LLM hors catalogue. À afficher **en texte brut**, avec la mention « suggestion non vérifiée ». Elle n'est jamais approuvable ni exécutable.

#### Documentation (RAG) et LLM

- `rag_status` (obligatoire) : ce que la documentation a apporté à l'analyse.

| Valeur | Signification |
|---|---|
| `USED` | au moins un passage cité (voir `rag_sources`) |
| `NOT_USED` | des passages trouvés, aucun cité |
| `NONE_RELEVANT` | aucune fiche pertinente : documentation à écrire |
| `UNAVAILABLE` | documentation en panne |
| `DISABLED` | documentation désactivée volontairement (ce n'est pas une panne) |
| `NOT_CONSULTED` | analyse par règle, sans LLM |

- `rag_sources` : seulement les passages **réellement cités** par l'analyse, dans l'ordre. Chacun indique `document` (identifiant de la fiche, par exemple `conteneur_oom`), `document_version` (version de la fiche utilisée), `section` (partie de la fiche, par exemple `Checks`) et `score` (pertinence, de 0 à 1). `rag_status` vaut `USED` si et seulement si `rag_sources` n'est pas vide.
- `llm_meta` : absent si aucun LLM n'a été appelé (alors `rag_status` = `NOT_CONSULTED`). Sinon : `provider`, `model`, `attempts`, `failure_cause` (code court, jamais un message d'erreur).

#### Ce que fait le backend

- Il crée l'incident à la première version reçue, puis le complète.
- Il garde la **version la plus grande**. Une version déjà reçue avec le même contenu reçoit `200` ; avec un contenu différent, `409` (section 5).
- Il fait passer les événements regroupés à `ANALYZED`.
- Il refuse (`422`) un message qui ne respecte pas le schéma, y compris une `schema_version` inconnue.

#### Point à décider : l'`id` du message (section 2)

La section 2 demande un `id` unique par message. L'analyse n'en a pas encore : le couple (`incident_id`, `version`) joue ce rôle, et il reste identique quand un message est renvoyé. **Proposition de l'équipe IA** : ajouter un `id` calculé à partir de ce couple (UUID version 5). Il respecte la règle commune et reste identique en cas de renvoi. À valider avec le backend.

### Message B : demande d'approbation (orchestrateur → backend)

`POST /api/v1/internal/approvals`

Quand l'analyse propose une **action sensible**, l'agent 2 demande une validation humaine au lieu d'agir.

```json
{
  "schema_version": "1.0",
  "id": "uuid de la demande",
  "trace_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "incident_id": "uuid de l'incident",
  "action_type": "RESTART_SERVICE",
  "target": "postgres",
  "risk": "HIGH",
  "evidence": "14 redémarrages en 20 minutes",
  "expires_at": "2026-10-05T11:00:00Z"
}
```

- `action_type` vient d'une **liste fermée**, jamais d'un texte libre : le LLM ne peut pas inventer une commande. Liste de départ : `READ_STATUS`, `READ_LOGS`, `RETRY_PIPELINE`, `RESTART_SERVICE`, `SCALE_OR_RESIZE`, `ROLLBACK_DEPLOYMENT`, `BLOCK_RELEASE`.
- `target` : ce sur quoi porte l'action, en général un composant du catalogue.
- `risk` : au moins `LOW`.
- `evidence` : les preuves montrées à la personne qui décide.
- `expires_at` : sans décision avant cette date, la demande passe à `EXPIRED` et l'action n'est pas exécutée.
- Seul un utilisateur du **rôle responsable** du type d'incident peut décider.

### Message C : décision humaine (backend → orchestrateur)

Le backend appelle l'orchestrateur pour **reprendre le traitement** mis en pause en attendant la décision. L'API des agents vérifie le jeton du client `intelliops-backend`, avec le droit `decisions:write` (section 4).

```json
{
  "schema_version": "1.0",
  "id": "uuid de la décision, créé par le backend",
  "trace_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "approval_id": "uuid de la demande",
  "status": "APPROVED",
  "decided_by": 12,
  "decided_at": "2026-10-05T10:15:00Z",
  "comment": "OK, redémarrage autorisé"
}
```

- `status` : `APPROVED`, `REJECTED` ou `EXPIRED`.
- Une décision ne sert **qu'une seule fois** : une décision déjà reçue ne relance jamais l'action une deuxième fois.
- `REJECTED` ou `EXPIRED` : l'action n'est pas exécutée.
- Adresse de l'orchestrateur à définir avec l'équipe IA.

### Message D : résultat d'une action (orchestrateur → backend)

`POST /api/v1/internal/actions` (droit `actions:report`)

L'orchestrateur exécute une action puis envoie le résultat, que le backend enregistre dans le journal d'audit. Deux cas (diagramme de séquence) :
- **action automatique** (lecture seule, étape 28) : pas de demande d'approbation, `approval_id` vaut `null` ;
- **action approuvée** (étape 35) : `approval_id` est celui de la demande approuvée.

```json
{
  "schema_version": "1.0",
  "id": "uuid du résultat",
  "trace_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "incident_id": "uuid de l'incident",
  "approval_id": "uuid de la demande, ou null pour une action automatique",
  "action_type": "READ_LOGS",
  "target": "backend",
  "status": "EXECUTED",
  "executed_at": "2026-10-05T10:15:30Z",
  "error": null
}
```

- `status` : `EXECUTED` ou `FAILED`. `error` est obligatoire si `FAILED`.
- Une action automatique est forcément en **lecture seule** (`READ_STATUS`, `READ_LOGS`) ; toute autre action exige une approbation.
- Une action qui a échoué n'est **jamais** relancée automatiquement.

## 10. Agent 3 (proposition du backend, à compléter par l'équipe IA)

> ⚠️ **Pour les membres responsables des agents.** Comme la section 9, cette section est une **base de départ** proposée par l'équipe backend. Les champs relèvent de **votre décision** : **enrichissez-les** par une Merge Request sur ce document, en respectant les règles communes (sections 1 à 7).

### Qui fait quoi

| Question | Qui décide | Pourquoi |
|---|---|---|
| **Qui** reçoit la notification ? | Backend | Les utilisateurs et leurs rôles sont dans sa base : un incident `BACKEND` va aux utilisateurs du rôle `BACKEND` |
| **Par quel canal** ? | Agent 3 | Son routage, dans son code (décision du 8 décembre 2026). Il n'y a pas de règles de notification réglables par l'administrateur |
| **Quel message** écrire ? | Agent 3 | Il rédige le texte à partir de l'analyse : service, incident, cause probable, action, sources |
| **Envoyer** réellement (email, Teams…) | Agent 3 | C'est son rôle |
| **Réessayer** si l'envoi échoue | Agent 3 | C'est lui qui envoie, donc lui qui voit l'échec |
| **Garder l'historique** des envois | Backend | L'agent 3 lui envoie le résultat |

### Pourquoi l'agent 3 ne choisit pas lui-même les destinataires

Pour choisir, il lui faudrait les utilisateurs et leurs rôles. Ces données appartiennent au backend, et les deux autres façons de les obtenir posent problème :

- **Lire directement la base du backend** : interdit par le dossier d'architecture (AD-02). Un changement de table casserait l'agent 3 sans prévenir, la base sera découpée en V2, et l'agent 3 aurait accès à toute la base, mots de passe compris : beaucoup trop de pouvoir pour un agent qui traite des logs potentiellement piégés.
- **Garder sa propre copie** des utilisateurs : les deux copies finissent par diverger. Un nouveau membre d'une équipe ne recevrait pas les alertes, une personne partie continuerait de les recevoir.

L'agent 3 **demande donc au backend**, à chaque incident :

- **une seule source de vérité** : utilisateurs et rôles n'existent qu'à un endroit ;
- **toujours à jour** : un changement fait par l'admin s'applique dès la notification suivante ;
- **moins de pouvoir pour l'agent 3** : il ne reçoit que les destinataires d'**un** incident.

### Le parcours

```
1. Agent 3 → backend : « À qui j'envoie pour cet incident ? »                       (message E)
2. Backend → agent 3 : la liste des destinataires et de leurs adresses
3. Agent 3 choisit le canal, rédige le message et l'envoie (en réessayant si besoin)
4. Agent 3 → backend : le résultat de l'envoi                                          (message F)
5. Le backend l'enregistre dans l'historique et fait passer les événements à NOTIFIED
```

### Message E : destinataires d'un incident (agent 3 → backend)

`GET /api/v1/internal/incidents/{id de l'incident}/recipients`

Réponse du backend :

```json
{
  "schema_version": "1.0",
  "incident_id": "uuid de l'incident",
  "recipients": [
    { "user_id": 12, "email": "ahmed@exemple.local" }
  ]
}
```

- Le backend construit la liste à partir du **type** de l'incident (donc du rôle responsable) : seulement les comptes actifs.
- Le **canal** n'est pas dans la réponse : c'est l'agent 3 qui le choisit. Il renvoie celui qu'il a utilisé dans le message F : `DASHBOARD`, `EMAIL` ou `TEAMS`, c'est-à-dire seulement les canaux qu'il sait envoyer. `SLACK` ou `SMS` seront ajoutés le jour où l'agent 3 les prendra en charge.
- `user_id` est le numéro de l'utilisateur dans la base du backend : l'agent 3 le **renvoie tel quel** dans le message F, sans l'interpréter.

### Message F : résultat d'un envoi (agent 3 → backend)

`POST /api/v1/internal/notifications`

```json
{
  "schema_version": "1.0",
  "id": "uuid de la notification",
  "trace_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "incident_id": "uuid de l'incident",
  "approval_id": null,
  "user_id": 12,
  "channel": "EMAIL",
  "recipient": "ahmed@exemple.local",
  "subject": "[HIGH] Le backend redémarre en boucle",
  "message": "Service : backend. Incident : redémarrages répétés. Cause probable : limite mémoire trop basse. Action : augmenter la limite mémoire. Sources : Docker, Prometheus.",
  "status": "SENT",
  "attempts": 2,
  "error": null,
  "sent_at": "2026-10-05T10:03:12Z"
}
```

- Un message F par destinataire et par canal.
- L'agent 3 envoie le résultat **une seule fois, après ses essais** : `SENT` (réussi), `FALLBACK_SENT` (incident `CRITICAL` : le canal prévu a échoué, envoyé par le canal de secours) ou `FAILED` (abandon après le nombre maximum d'essais). Il ne renvoie pas le même `id` avec un autre statut (voir section 5 : ce serait un `409`). Les états intermédiaires (`PENDING`, `RETRYING`) restent dans ses propres traces, avec le `trace_id`.
- **Canal de secours** : règle technique de l'agent 3 (dans son code, pas dans les réglages de l'administrateur). Avec `FALLBACK_SENT`, `channel` est le canal **réellement utilisé**.
- `attempts` : nombre d'essais effectués.
- `error` : obligatoire si `FAILED`. `sent_at` : obligatoire si `SENT`.
- `approval_id` : rempli si la notification contient un lien pour approuver une action (message B).
- `message` et `subject` : secrets masqués.

## 11. Paramètres de l'IA

Pour l'écran **Paramètres > IA**. Un seul réglage est choisi par l'administrateur : **le fournisseur du LLM** (`OLLAMA` ou `OPENAI`), c'est-à-dire où l'agent 2 envoie ses analyses. Tout le reste (adresse, modèle, clé, seuils) appartient au `.env` et à l'équipe IA : le backend **demande** leur valeur à chaque affichage et n'en garde aucune copie. Ce qui est affiché est donc ce qui tourne vraiment.

### Fournisseur choisi (agent 2 → backend)

`GET /api/v1/internal/settings/llm` (droit `settings:read`), **avant chaque analyse** :

```json
{
  "schema_version": "1.0",
  "llm_provider": "OLLAMA",
  "updated_at": "2026-12-09T10:15:00Z"
}
```

- `llm_provider` : `OLLAMA` (LLM local, les données ne sortent pas) ou `OPENAI` (API OpenAI, les données partent sur Internet). L'agent 2 utilise l'adresse, le modèle et la clé **de son propre `.env`** pour ce fournisseur : le backend n'en envoie jamais.
- **Règle de sécurité de l'agent 2** : s'il ne peut pas lire ce choix (backend injoignable, `401`, `403`, réponse inattendue), il utilise **`OLLAMA`**. En cas de doute, les données ne sortent pas.

### État des agents (backend → agents)

`GET {AGENTS_API_URL}/status` (réseau `backend-net`, par exemple `http://agents-api:8080/status`)

Réponse attendue des agents :

```json
{
  "schema_version": "1.0",
  "version": "0.1.0",
  "llm": { "provider": "ollama", "model": "llama3.1:8b" },
  "available_providers": ["OLLAMA"],
  "thresholds": {
    "confidence": 0.7,
    "similarity": null,
    "dedup_window_minutes": null
  }
}
```

- **Jamais de secret** dans cette réponse (ni clé API, ni adresse avec mot de passe) : le backend ne garde de toute façon que les champs ci-dessus.
- `version` : version des agents ; lettres, chiffres, `.`, `_`, `+`, `-`, 50 caractères au plus.
- `llm.provider` (50 caractères au plus) et `llm.model` (100 au plus, `:` et `/` permis) : ce qui est réellement utilisé (`LLM_PROVIDER`, `LLM_MODEL`).
- `available_providers` : les fournisseurs **prêts** dans les agents, parmi `OLLAMA` et `OPENAI`. `OPENAI` seulement si sa clé est dans leur `.env`. L'administrateur ne peut choisir OpenAI que s'il est dans cette liste (sinon `409` : toutes les analyses échoueraient).
- `thresholds.confidence` : sous ce score de confiance du LLM, l'agent 2 se replie sur ses règles (`FALLBACK`). Entre 0 et 1.
- `thresholds.similarity` : à partir de ce score, deux événements sont considérés comme le même problème. Entre 0 et 1.
- `thresholds.dedup_window_minutes` : durée pendant laquelle les doublons sont regroupés. De 1 à 1440.
- Un seuil que les agents n'utilisent pas (encore) vaut **`null`**, mais la clé est **toujours présente**.
- Réponse en moins de 2 secondes, sans redirection. Sinon le backend affiche les agents `OFFLINE` ; une réponse hors de ce format est affichée `INVALID`, sans aucune de ses valeurs.

Le bouton **« Tester la connexion »** (administrateur) n'appelle pas les agents : le backend appelle directement le LLM local, `LLM_BASE_URL` + `/api/version` (route Ollama sans effet). L'adresse vient du `.env`, jamais de l'écran.

## 12. À faire

### Backend

| Tâche | Quand |
|---|---|
| ~~Jeton de service (middleware) pour les routes `/api/v1/internal/...`~~ ✅ Fait : conteneur `backend-internal` + JWT Keycloak (section 4) | — |
| Route `POST /api/v1/internal/events` : validation, recherche de la source, doublons, réponses de la section 5 | Maintenant |
| Validation de `component` : minuscules, chiffres et tirets, **ou** `UNKNOWN` | Avec la route |
| Table des événements rejetés, avec la raison du refus | Plus tard |
| Agent 2 : colonnes de l'analyse (message A : `analysis_status`, `version`, `changes_from_previous`, `criticality_reasons`, `evidence`, `human_review_required`, `recommended_action`, `unverified_suggestion`, `rag_status`, `llm_meta`) ; colonnes et statuts de l'approbation (message B : `expires_at`, `EXPIRED`, `EXECUTED`, `FAILED`…) | Message A : maintenant (contrat 1.1 décidé). Message B : quand l'équipe IA aura validé la suite de la section 9 |
| Agent 2 : routes des messages A, B et D, appel du message C, passage automatique des demandes à `EXPIRED` | Après les colonnes |
| Agent 3 : colonnes de la section 10 (`external_id`, `trace_id`, `approval_id`, `attempts`) et routes des messages E et F | Quand l'équipe IA aura validé la section 10 |
| ~~Paramètres > IA (`GET /api/v1/settings/ai`, choix du fournisseur, test du LLM, route interne `settings/llm`)~~ ✅ Fait (section 11) | — |
| Recréer un seeder de démo pour le tableau de bord. Il remplit **tous** les champs du contrat pour chaque type (événement, incident, analyse, approbation, notification), avec des valeurs conformes aux exemples JSON. Il ne s'exécute pas automatiquement : on le lance à la main avec `php artisan db:seed --class=DemoScenarioSeeder` | Quand les sections 9 et 10 seront validées et leurs colonnes ajoutées |

### Équipe IA

| Tâche | Quand |
|---|---|
| Écrire les types d'incident en MAJUSCULES (`BACKEND`, `INFRASTRUCTURE`…) dans `app/catalogue/models.py`, `components.yaml`, les tests du catalogue et l'ADR 0002 | Maintenant : sinon le backend refusera les incidents |
| Agent 1 : `component = UNKNOWN` et `payload.component_raw` quand le nom n'est pas dans le catalogue | Maintenant |
| Agent 2 : règles de la section « Ce que fait l'agent 2 avec un composant `UNKNOWN` » | Maintenant |
| Lire dans `app/config.py` les variables fournies par Compose (`BACKEND_API_URL`, `KEYCLOAK_TOKEN_URL`, et pour chaque agent et l'orchestrateur son `*_CLIENT_ID` et son `*_SECRET`), obtenir et renouveler le jeton **de l'identité qui appelle** (section 4), puis le client HTTP qui envoie les événements | Maintenant |
| **Décider les champs de l'agent 2** et les ajouter dans votre contrat (`agents/app/contracts/`). La section 9 est une proposition du backend : leur contenu est votre décision | Prochaine étape du contrat |
| Indiquer l'adresse de l'orchestrateur qui reçoit la décision humaine (message C), et y vérifier le jeton du client `intelliops-backend` (droit `decisions:write`) | Avec la section 9 |
| Garder les étapes internes de LangGraph (nœuds, appels au LLM, tentatives) dans vos logs ou traces **avec le `trace_id`** de chaque message, pour pouvoir les relier au journal d'audit (section 4, Traçabilité) | Avec les agents |
| **Décider les champs de l'agent 3** et les ajouter dans votre contrat (`agents/app/contracts/`). La section 10 (partage des rôles et champs) est une proposition du backend | Après l'agent 2 |
| Ajouter la route `GET /status` à l'API des agents (section 11), avec vos valeurs réelles et `available_providers` : le backend les affiche telles quelles. Un seuil que vous n'utilisez pas encore vaut `null` | Avant l'écran Paramètres > IA |
| Agent 2 : lire le fournisseur choisi (`GET /api/v1/internal/settings/llm`, droit `settings:read`) **avant chaque analyse**, et utiliser **Ollama** s'il ne peut pas le lire | Avant l'écran Paramètres > IA |

### Toute l'équipe

| Tâche | Quand |
|---|---|
| Le catalogue des composants décrit l'application **surveillée** : décider laquelle, et en faire une configuration fournie par chaque déploiement (le fichier actuel devient un exemple) | Avec l'équipe IA |
| **Journal d'audit** : écrire avec `AuditTrail` / `AuditRecord` (l'ancien `AuditLogger` n'existe plus), noms d'actions en MAJUSCULES déclarés dans `AuditAction`. Mettre à jour la base de développement avec `make db-init` (les agents perdent leurs droits sur le journal, nouvelles règles). Guide : `docs/architecture/audit.md` | Après la fusion |
| **Installer la nouvelle dépendance du backend** (`firebase/php-jwt`, vérification des JWT) dans le volume Docker : `docker compose exec backend composer install`. Le volume `vendor` ne se met pas à jour tout seul : sans cette commande, `backend-internal` échoue au premier appel d'un agent. Erreur de certificat (Avast…) : voir `docs/architecture/keycloak.md` | Une fois, après la fusion de Keycloak |
| **Supprimer les anciennes données de démo.** Le seeder de démo (`DemoScenarioSeeder`, ajouté le 25 novembre) est retiré : le seeding ne crée plus que les comptes et les sources (les règles de notification ont été retirées le 8 décembre). **Pourquoi** : des données de démo servent de modèle (l'équipe frontend construit ses écrans dessus). Elles doivent donc respecter **tous** les champs du contrat. Celles-ci ne le font plus : identifiant `EVT-00125` au lieu d'un UUID, pas de `trace_id`, action d'approbation en texte libre au lieu d'un `action_type`, pas de `needs_review` ni d'`expires_at`… Et on ne peut pas encore les corriger, puisque les champs de l'incident, de l'analyse, de l'approbation et de la notification attendent la décision de l'équipe IA (sections 9 et 10). Mais l'événement `EVT-00125`, son incident, son analyse et son approbation **restent dans la base de chacun**. Pour les supprimer : `docker compose up -d postgres`, puis `cd backend` et `php artisan migrate:fresh --seed`. ⚠️ Cette commande efface toutes les données de développement : les comptes et la configuration sont recréés, le reste est perdu | Une fois, après la fusion |
