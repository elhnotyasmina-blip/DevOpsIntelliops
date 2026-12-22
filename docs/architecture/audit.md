# Journal d'audit

Le journal d'audit répond au garde-fou **« Tout tracer »** du sujet : **quelle action** a eu lieu, **qui** en est responsable, sur quoi, quand et d'où. Personne ne peut le modifier, et une ligne trafiquée est détectée. Seul l'administrateur le consulte, en lecture seule.

## Principe

| Règle | Comment elle est garantie |
|---|---|
| **Ajout seul** | Le rôle PostgreSQL `backend` a seulement `INSERT` et `SELECT`. Un trigger refuse `UPDATE`, `DELETE` et `TRUNCATE`, **même à l'administrateur** |
| **Fraude détectable** | Chaque ligne contient l'empreinte (SHA-256) de son contenu et de la ligne précédente, comme les maillons d'une chaîne. `audit.verify_chain()` recalcule tout et signale une ligne modifiée ou supprimée |
| **Numéro et date fixés par PostgreSQL** | L'application ne peut ni antidater une ligne, ni choisir son numéro, ni imposer son empreinte. Les numéros se suivent sans trou |
| **Les agents n'y ont pas accès** | Le rôle `agents` n'a aucun droit sur le schéma `audit`. Le **backend** trace chaque message reçu d'un agent, avec l'identité Keycloak authentifiée : un agent piégé ne peut pas écrire de fausse ligne |
| **Pas d'action sans trace** | Si l'écriture échoue, l'action est annulée (erreur `500`) |
| **Rien n'est oublié** | Filet de sécurité : une modification qui n'a pas écrit sa propre ligne est tracée automatiquement (`HTTP_REQUEST`, voir plus bas) |
| **Pas de secret** | Les détails dont le nom évoque un secret (`password`, `token`, `secret`, `authorization`, `cookie`, `api_key`, `private_key`, `credential`) sont remplacés par `***`. Le filet de sécurité n'enregistre jamais le contenu des requêtes |
| **Consultation réservée et tracée** | Administrateur uniquement, routes en lecture seule ; chaque recherche de l'administrateur est elle-même tracée |
| **Conservation limitée** | 1 an, puis archivage tracé : [ADR 0005](../adr/0005-conservation-journal-audit.md) |

Fichiers :

| Fichier | Rôle |
|---|---|
| [`infra/postgres/init/02-audit.sql`](../../infra/postgres/init/02-audit.sql) | Table `audit.audit_logs`, triggers, chaînage, `verify_chain()`, droits |
| `backend/app/Shared/Audit/AuditTrail.php` | Écriture, utilisée par le code métier : `$audit->record(...)` |
| `backend/app/Shared/Audit/AuditRecord.php` | Une ligne : acteur, action, sujet, détails (masqués), IP |
| `backend/app/Shared/Audit/AuditAction.php`, `AuditSubject.php`, `ActorType.php` | Valeurs autorisées |
| `backend/app/Shared/Http/Middleware/RecordUnauditedRequests.php` | Filet de sécurité (`HTTP_REQUEST`) |
| `backend/app/Shared/Console/VerifyAuditChainCommand.php` | Commande `php artisan audit:verify` |
| `backend/app/Modules/Audit/` | Consultation par l'administrateur (lecture seule) |

## Une ligne du journal

| Colonne | Contenu | Rempli par |
|---|---|---|
| `id` | Numéro, dans l'ordre de la chaîne | PostgreSQL |
| `occurred_at` | Date et heure (UTC) | PostgreSQL |
| `actor_type` | `USER`, `AGENT` ou `SYSTEM` | Application |
| `actor_id` | Utilisateur : son `id`. Agent : son identité Keycloak (`intelliops-agent-extraction`…). Vide si personne n'est connecté | Application |
| `action` | Voir la liste ci-dessous | Application |
| `subject_type`, `subject_id` | Sur quoi porte l'action, par exemple `USER` / `12` | Application |
| `details` | Objet JSON : contexte utile, `trace_id` pour les agents | Application |
| `ip` | Adresse réelle de l'appelant (voir « Adresse IP ») | Application |
| `prev_hash`, `hash` | Chaînage | PostgreSQL |

**Écriture des valeurs** : la règle générale du projet s'applique, sans exception (contrat d'échange, section 3) : valeurs fixes en **MAJUSCULES**, mots séparés par `_`. Les premières lignes de test des bases de développement peuvent contenir d'anciennes valeurs en minuscules (`user`, `approval.approved`) : le journal ne se modifie pas, elles restent. PostgreSQL refuse ce format pour toute nouvelle ligne.

## Actions tracées

### Aujourd'hui

| Action | Quand | Acteur | Détails |
|---|---|---|---|
| `USER_LOGIN_SUCCEEDED` | Connexion réussie | L'utilisateur | — |
| `USER_LOGIN_FAILED` | Mauvais email ou mot de passe | Personne (`actor_id` vide) | `email` tapé, **jamais le mot de passe** : permet de voir qu'un compte est attaqué |
| `USER_LOGOUT` | Déconnexion | L'utilisateur | — |
| `PASSWORD_RESET_REQUESTED` | « Mot de passe oublié » | Personne | `email` tapé. Tracé même si l'email est inconnu, sans indiquer s'il existe |
| `PASSWORD_RESET_COMPLETED` | Mot de passe changé avec un lien valide | L'utilisateur | — (dans la même transaction que le changement) |
| `PASSWORD_RESET_FAILED` | Lien invalide ou expiré | Personne | `email`, `reason` |
| `PROFILE_UPDATED` | Paramètres > Mon compte : l'utilisateur change son nom | L'utilisateur | `before`, `after` (`name`) |
| `PASSWORD_CHANGED` | Mon compte : mot de passe changé (ses autres sessions sont fermées) | L'utilisateur | — (dans la même transaction) |
| `PASSWORD_CHANGE_FAILED` | Mon compte : mot de passe actuel incorrect | L'utilisateur | `reason`. Plusieurs échecs peuvent signaler une session volée |
| `SOURCE_CREATED`, `SOURCE_DELETED` | Paramètres > Sources : source ajoutée, ou supprimée (seulement sans événement) | L'administrateur | `name`, `type` (+ `is_active` à la création) |
| `SOURCE_UPDATED` | Source renommée, activée ou mise en pause | L'administrateur | `before`, `after` : seulement les champs modifiés |
| `NOTIFICATION_RULE_CREATED`, `_UPDATED`, `_DELETED` | **Plus écrites** depuis le 8 décembre 2026 (règles de notification retirées : l'agent 3 choisit lui-même ses canaux). Gardées pour lire les anciennes lignes | — | — |
| `LLM_PROVIDER_CHANGED` | Paramètres > IA : l'administrateur choisit où partent les analyses (Ollama ou OpenAI) | L'administrateur | `before`, `after` (`llm_provider`) |
| `LLM_PROVIDER_CHANGE_FAILED` | Choix refusé : mot de passe incorrect, ou fournisseur pas prêt dans les agents | L'administrateur | `reason` (`CURRENT_PASSWORD_INCORRECT` ou `PROVIDER_NOT_AVAILABLE`), et pour le second `llm_provider`, `agents_status`. Plusieurs échecs peuvent signaler une session volée |
| `LLM_CONNECTION_TESTED` | Paramètres > IA : l'administrateur teste la connexion au LLM | L'administrateur | `status` (`ONLINE` ou `OFFLINE`), `latency_ms` |
| `INCIDENT_STATUS_CHANGED` | Page Incidents : un humain change le statut (pris en charge, résolu, clos, rouvert) | L'administrateur ou un membre du rôle responsable | `incident_type`, `previous_status`, `new_status` (dans la même transaction) |
| `AGENT_SCOPE_DENIED` | Un agent **reconnu** appelle une route sans en avoir le droit (`403`) | L'agent | `required_scope`, `method`, `path`, `trace_id` |
| `AUDIT_VIEWED` | L'administrateur consulte le journal | L'administrateur | `filters` (une recherche, + `view: access_logs` pour la liste des consultations) ou `log_id` (une ligne ouverte) |
| `HTTP_REQUEST` | Filet de sécurité : modification sans ligne propre | L'utilisateur ou l'agent | `method`, `path`, `route`, `status` (+ `trace_id` pour un agent) |

Un appel sans jeton ou avec un jeton invalide (`401`), et plus généralement **tout appel anonyme refusé**, n'est pas tracé : n'importe qui peut en envoyer des milliers et remplir le journal. La raison du refus est dans les logs de l'application.

### Noms prévus pour les prochaines routes

À ajouter dans `AuditAction` **avec** la fonctionnalité, pas avant. Un nom déjà écrit dans le journal ne change plus jamais.

| Action | Route (contrat d'échange) | Acteur |
|---|---|---|
| `EVENT_RECEIVED` | Message A : événement reçu de l'agent 1 | `intelliops-agent-extraction` |
| `EVENT_IGNORED` | Événement écarté par le filtrage | `intelliops-agent-analysis` |
| `INCIDENT_CREATED`, `INCIDENT_UPDATED` | Incident et analyse de l'agent 2 | `intelliops-agent-analysis` |
| `APPROVAL_REQUESTED` | Message B : demande d'approbation | `intelliops-orchestrator` |
| `APPROVAL_DECIDED` | Décision humaine (approuver ou refuser) | L'utilisateur |
| `ACTION_REPORTED` | Message D : résultat d'une action | `intelliops-orchestrator` |
| `NOTIFICATION_RECORDED` | Résultat d'une notification | `intelliops-agent-notification` |
| `USER_CREATED`, `USER_ROLE_CHANGED`, `USER_DEACTIVATED` | Gestion des utilisateurs (page séparée : un compte est désactivé, jamais supprimé) | L'administrateur |
| `AUDIT_ARCHIVED` | Archivage annuel ([ADR 0005](../adr/0005-conservation-journal-audit.md)) | Le système |

Pour l'analyse, le journal garde **qui** a analysé **quoi** et **quand** (l'agent 2, l'incident n°12), pas le texte de l'analyse, qui va dans la table des analyses.

### Étapes internes des agents (LangGraph)

Les étapes internes de l'orchestrateur et des agents ne vont **pas** dans ce journal : chaque nœud du graphe, chaque appel au LLM, les nouvelles tentatives. Les agents n'ont pas le droit d'y écrire, et ce sont des informations techniques, pas des responsabilités.

**Pour l'équipe IA :** garder ces étapes dans vos propres logs ou traces, **avec le `trace_id`** du message. C'est le lien entre les deux. L'administrateur voit `INCIDENT_CREATED` avec `trace_id: abc-123` ; vous retrouvez `abc-123` dans vos traces et tout le raisonnement de LangGraph pour cet incident.

## Tracer une nouvelle action

1. Ajouter le nom dans `AuditAction` (et, si besoin, le sujet dans `AuditSubject`).
2. Écrire la ligne **dans la même transaction** que l'action :

```php
public function store(StoreEventRequest $request, AuditTrail $audit): JsonResponse
{
    $event = DB::transaction(function () use ($request, $audit) {
        $event = Event::create([...]);

        // Acteur = identité Keycloak authentifiée ; trace_id du message ajouté tout seul
        $audit->record(AuditRecord::agent($request, AuditAction::EventReceived, AuditSubject::Event, $event->id));

        return $event;
    });

    return response()->json([...], 201);
}
```

Pour un utilisateur : `AuditRecord::user($request->user()->id, AuditAction::..., $request, AuditSubject::..., $id)`. Pour une tâche automatique : `AuditRecord::system(...)`.

3. Tester avec le journal en mémoire, déjà branché dans chaque test (`Tests\TestCase`) :

```php
$this->audit->assertRecorded(AuditAction::EventReceived,
    fn (AuditRecord $r) => $r->actorId === 'intelliops-agent-extraction');

$this->audit->failNextWrites();   // panne simulée : l'action doit être annulée
```

**À ne jamais faire :**
- mettre un secret dans les détails (le masquage est un filet de sécurité, pas une excuse) ;
- utiliser comme acteur une valeur envoyée par l'agent : toujours `AuditRecord::agent($request, ...)`, qui lit l'identité Keycloak ;
- attraper l'exception de `record()` pour continuer sans trace ;
- compter sur le filet de sécurité : une ligne `HTTP_REQUEST` dans le journal signale une route qui devrait écrire sa ligne précise.

## Filet de sécurité (`HTTP_REQUEST`)

Le middleware `RecordUnauditedRequests` est appliqué à toutes les routes API, publiques **et** internes (agents). Pour chaque `POST`, `PUT`, `PATCH` ou `DELETE` :

| Cas | Ce qui est écrit |
|---|---|
| La route a écrit sa propre ligne | Rien de plus (pas de doublon) |
| Elle n'en a écrit aucune, appelant connu (utilisateur ou agent) | `HTTP_REQUEST` : méthode, adresse, nom de la route, code de réponse (y compris un refus `403` ou `422`) |
| Appelant anonyme | Rien (voir plus haut) |
| Marquer une notification comme lue (`notifications.read`, `notifications.read-all`), réussi | Rien : action sans risque et très fréquente, déjà datée dans `notification_logs.read_at`. Un refus reste tracé |
| Lecture (`GET`) | Rien |

La seule exception est la liste `EXEMPT_ROUTES` du middleware. À part elle, il garantit que **rien ne passe sans trace**, même dans une route future mal codée. Il ne remplace pas la ligne précise : il est écrit **après** l'action, il ne peut donc pas l'annuler si le journal est en panne.

## Adresse IP

Le navigateur passe toujours par le frontend (nginx), qui transmet la vraie adresse dans l'en-tête `X-Forwarded-For`. Le backend ne croit cet en-tête que s'il vient d'un réseau Docker privé (`config/app.php`, `trusted_proxies`, variable `TRUSTED_PROXIES`), seulement pour l'IP et le protocole (jamais `X-Forwarded-Host`), et jamais dans le conteneur `backend-internal`.

nginx **remplace** l'en-tête par l'adresse qu'il voit (`frontend/docker/nginx.conf`) : un client ne peut pas choisir l'IP enregistrée. Sans ce réglage, toutes les lignes auraient l'IP du frontend, et la limite de 5 connexions par minute serait partagée par tous les utilisateurs.

En développement, l'adresse enregistrée est celle de la passerelle Docker (`172.x.x.x`) : tous les appels viennent de ta machine, c'est normal.

## Consulter le journal (administrateur)

Routes en **lecture seule**, réservées à l'administrateur (gate `view-audit`, voir [`rbac.md`](rbac.md)). Contrat complet et exemples : [`docs/openapi.yaml`](../openapi.yaml), tag `Audit`.

| Route | Rôle |
|---|---|
| `GET /api/v1/audit/logs` | Traces de l'application (tout **sauf** `AUDIT_VIEWED`), du plus récent au plus ancien. Filtres : `from`, `to`, `action`, `actor_type`, `actor_id`, `actor_role`, `subject_type`, `subject_id`, `trace_id`, et la barre de recherche `search`. Pagination par curseur : `per_page` (50 par défaut, 100 au plus), `cursor` = `meta.next_cursor` de la page précédente |
| `GET /api/v1/audit/access-logs` | Consultations du journal par l'administrateur (`AUDIT_VIEWED` **seulement**), mêmes filtres et même pagination |
| `GET /api/v1/audit/logs/{id}` | Une ligne précise (des deux listes) |
| `GET /api/v1/audit/verify` | Intégrité : `INTACT` ou `ALTERED`, avec les lignes en cause (`CONTENT_MODIFIED`, `CHAIN_BROKEN`). Relit tout le journal : 10 appels par minute au plus |

Chaque réponse donne l'acteur avec son **nom**, son **email** et son **rôle** (utilisateurs) ; les colonnes de chaînage ne sont pas exposées. Email et rôle sont les valeurs **actuelles** de l'utilisateur, pas celles du moment de l'action : un changement de rôle se lit dans la ligne `USER_ROLE_CHANGED`.

**Recherche** (`search`) : une partie du nom ou de l'email de l'utilisateur qui a agi, sans tenir compte des majuscules. **`actor_role`** : le rôle actuel de cet utilisateur. Les agents et le système n'ont ni nom ni rôle : ils ne sortent jamais d'une recherche ni d'un filtre par rôle.

**Deux listes, un seul journal** : les consultations de l'administrateur sont montrées à part pour ne pas noyer les traces de l'application, mais elles restent dans la même table et la même chaîne (une seule vérification d'intégrité).

**L'administrateur est tracé lui aussi** (`AUDIT_VIEWED`) : une ligne par **recherche** (la première page, avec les filtres, dans les deux listes) et une par **ligne ouverte**. Les pages suivantes d'une même recherche ne sont pas tracées, pour ne pas remplir le journal. Si la trace ne peut pas être écrite, rien n'est montré.

Aucune route ne crée, ne modifie ni ne supprime une ligne : un `POST`, `PUT`, `PATCH` ou `DELETE` reçoit `405`.

## Pour l'équipe frontend : la page du journal

Contrat complet dans Swagger UI (`docs/openapi.yaml`, tag `Audit`). Les règles ci-dessous ne s'y voient pas toutes, mais elles comptent.

### 1. Accès

- Page **réservée à l'administrateur** : cacher le menu aux autres rôles. C'est le backend qui protège vraiment (`403` sinon).
- Mêmes cookies de session que les autres appels (`withCredentials`).
- **Lecture seule** : aucun bouton pour modifier ou supprimer. Ces routes n'existent pas.

### 2. ⚠️ Chaque recherche est enregistrée dans le journal

Chaque nouvelle recherche (appel **sans** `cursor`) écrit une ligne `AUDIT_VIEWED`, et chaque ligne ouverte en détail aussi.

| À faire | À ne pas faire |
|---|---|
| Lancer la recherche avec un **bouton « Rechercher »**, ou après une pause dans la saisie (la **barre de recherche** surtout) | Lancer une recherche **à chaque lettre tapée** (des dizaines de lignes pour un seul mot) |
| Rafraîchir quand l'administrateur le demande | **Rafraîchir automatiquement** la liste toutes les X secondes |
| Ouvrir le détail quand l'administrateur clique | **Précharger** le détail des lignes |

### 3. Pagination par curseur

- Pas de numéros de page (« page 3 sur 12 ») : seulement **« Suivant »** (`meta.next_cursor`) et **« Précédent »** (`meta.prev_cursor`).
- Renvoyer **les mêmes filtres** avec le curseur.
- `next_cursor` à `null` : dernière page.

### 4. Filtres

- **Barre de recherche** → `search` (nom ou email, en partie). **Menu « Rôle »** → `actor_role`. Les deux se combinent entre eux et avec les autres filtres.
- **Deux onglets** : « Traces de l'application » → `GET /api/v1/audit/logs` ; « Consultations du journal » → `GET /api/v1/audit/access-logs`. Le filtre `action` n'a pas de sens dans le second onglet (toujours `AUDIT_VIEWED`).
- Valeurs fixes en **MAJUSCULES** : prendre les listes dans l'OpenAPI (`AuditAction`, `AuditActorType`, `AuditSubjectType`, `UserRole`), ne pas les recopier à la main.
- Dates : ISO 8601 avec le fuseau (`2026-12-01T00:00:00Z` ou `2026-12-01T01:00:00+01:00`), converties en UTC par le backend.
- Valeur invalide : `422`, avec le champ en erreur.

### 5. Affichage

| Champ | Comment l'afficher |
|---|---|
| `occurred_at` | Reçu en UTC (`Z`) : l'afficher à l'**heure locale** |
| `actor.name` | Peut être `null` (agent, système, personne non connectée, utilisateur supprimé) : afficher alors le libellé du tableau suivant |
| `actor.email`, `actor.role` | À côté du nom (rôle en badge). `null` dans les mêmes cas que le nom (et `role` aussi pour un utilisateur sans rôle) : ne rien afficher |
| `action` | Traduire le code en libellé (`USER_LOGIN_FAILED` → « Connexion échouée »), avec un **repli sur le code brut** si inconnu : de nouvelles actions arriveront avec les prochaines fonctionnalités |
| `details` | Toujours un objet, mais son contenu **varie selon l'action** : l'afficher en liste « clé : valeur », sans supposer qu'un champ précis existe |
| `details.trace_id` | **Cliquable** : filtre toutes les lignes du même message d'agent (`?trace_id=...`) |
| `ip` | En développement, toujours `172.x.x.x` (tous les appels viennent de la même machine) : normal |

Libellés des acteurs sans nom :

| `actor.type` / `actor.id` | Libellé |
|---|---|
| `AGENT` / `intelliops-agent-extraction` | Agent 1 — Extraction |
| `AGENT` / `intelliops-agent-analysis` | Agent 2 — Analyse |
| `AGENT` / `intelliops-agent-notification` | Agent 3 — Notification |
| `AGENT` / `intelliops-orchestrator` | Orchestrateur |
| `USER` sans `id` | Personne non connectée |
| `USER` avec `id` mais sans `name` | Utilisateur supprimé (n°`id`) |
| `SYSTEM` | Système |

### 6. Badge d'intégrité (`GET /api/v1/audit/verify`)

- L'appeler **à l'ouverture de la page**, ou avec un bouton « Vérifier ». **Jamais en boucle** : 10 appels par minute au plus (`429` au-delà), et chaque appel relit tout le journal.
- `INTACT` : badge vert. `ALTERED` : alerte rouge, avec la liste des lignes en cause (`CONTENT_MODIFIED` : ligne modifiée ; `CHAIN_BROKEN` : ligne précédente supprimée ou remplacée).

### 7. Erreurs

| Code | Signification | Que faire |
|---|---|---|
| `401` | Session expirée | Page de connexion |
| `403` | L'utilisateur n'est pas administrateur | Message « accès réservé » |
| `404` | Ligne inexistante | Message « ligne introuvable » |
| `422` | Filtre invalide | Afficher l'erreur sous le champ concerné |
| `429` | Trop de vérifications d'intégrité | Réessayer dans une minute |
| `500` | Journal indisponible | Message d'erreur : rien n'est affiché, c'est voulu (pas de consultation sans trace) |

### 8. Données pour tester

Pas de données de démo pour l'audit : en développement, se connecter, se déconnecter ou se tromper de mot de passe écrit des lignes. Compte administrateur de développement : `admin@intelliops.local`, mot de passe `password`. Les premières lignes d'une ancienne base de développement peuvent contenir des valeurs en minuscules (`user`, `approval.approved`) : le repli de l'affichage doit les accepter.

## Vérifier le journal

- **Automatiquement chaque nuit** à 2 h (UTC) : conteneur `backend-scheduler` (`php artisan schedule:work`, tâche déclarée dans `backend/routes/console.php`).
- **À la demande** : `make audit-verify` (ou `docker compose exec backend php artisan audit:verify`), ou la route `GET /api/v1/audit/verify`.

| Résultat | Signification |
|---|---|
| `Journal d'audit intact (N lignes).`, code 0 | Rien à signaler |
| `Ligne 12 : contenu modifie` | Le contenu de la ligne 12 a été changé après son écriture |
| `Ligne 13 : chainage rompu` | La ligne avant la 13 a été supprimée ou remplacée |
| Code 1 + log `CRITICAL` « Journal d'audit altere » | À brancher sur une alerte (logs du conteneur `backend-scheduler`) |

## Tests

| Quoi | Où | Commande |
|---|---|---|
| Garanties de PostgreSQL : ajout seul, droits, numéro et date imposés, MAJUSCULES, écritures simultanées, détection de fraude | [`infra/postgres/tests/audit_test.sh`](../../infra/postgres/tests/audit_test.sh) | `make test-db` (PostgreSQL jetable, aussi en CI : job `test-db`) |
| Écriture : masquage, actions tracées, « pas d'action sans trace » | `backend/tests/Unit/AuditRecordTest.php`, `DatabaseAuditTrailTest`, `AgentAuditTest`, `app/Modules/Users/Tests/Feature/AuthAuditTest.php` | `make test-backend` |
| Consultation : accès admin, lecture seule, filtres, pagination, trace de la consultation, intégrité | `backend/tests/Feature/AuditLogApiTest.php` | `make test-backend` |
| Filet de sécurité, vraie IP, commande | `RecordUnauditedRequestsTest`, `TrustedProxiesTest`, `VerifyAuditChainCommandTest` | `make test-backend` |

Les tests PHP tournent sur un PostgreSQL jetable, initialisé avec les scripts
`infra/postgres/init`, comme en production. Les tests métier utilisent le journal
en mémoire (`Tests\Fakes\InMemoryAuditTrail`) pour isoler la logique applicative.
Les tests d'écriture et de consultation du journal utilisent le vrai schéma
`audit`. Les données de test sont annulées par les transactions de
`RefreshDatabase`. Les garanties propres à la base restent vérifiées
séparément avec `make test-db`.

## Base existante

Les modifications de `02-audit.sql` s'appliquent sur un volume PostgreSQL existant avec :

```powershell
make db-init
```

Le script est rejouable. Il retire aussi les droits que les agents avaient sur le journal dans les premières versions.
