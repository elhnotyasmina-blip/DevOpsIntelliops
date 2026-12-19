# Page Incidents

Contrat complet et exemples : [`docs/openapi.yaml`](../openapi.yaml), tag `Incidents`. Droits : [`rbac.md`](rbac.md).

## Qui voit quoi

| | ADMIN | Membre IT | Sans rôle |
|---|---|---|---|
| Liste, compteurs, détail | Tous les incidents | Uniquement **son espace** (le type d'incident dont son rôle est responsable) | ❌ `403` |
| Changer le statut | ✅ | ✅ uniquement son espace | ❌ |

Un incident d'un autre espace : `403` sur le détail, absent de la liste et des compteurs.

## Routes

| Route | Rôle |
|---|---|
| `GET /api/v1/incidents` | Liste, filtrée et paginée (dernière mise à jour d'abord) |
| `GET /api/v1/incidents/summary` | Compteurs du bandeau et des onglets, sur tout l'espace (sans les filtres) |
| `GET /api/v1/incidents/{id}` | Détail : analyse de l'agent 2, demandes de validation, événements (50 plus récents) |
| `GET /api/v1/incidents/{id}/timeline` | Chronologie du traitement : 6 étapes, toujours dans le même ordre |
| `PATCH /api/v1/incidents/{id}/status` | Changer le statut (`{"status": "ACKNOWLEDGED"}`) |

## Statuts

Les agents créent l'incident (`OPEN`). Ensuite, **seuls les humains** changent son statut : un agent ne peut pas savoir si le problème est vraiment réglé (contrat d'échange, section 6).

```
         ┌──────────── Rouvrir ────────────┐
         ▼                                 │
      OPEN ──Prendre en charge──► ACKNOWLEDGED ──Marquer résolu──► RESOLVED ──Clore──► CLOSED
         │                                                            ▲
         └─────────────────── Marquer résolu ─────────────────────────┘
```

| Depuis | Vers | Bouton |
|---|---|---|
| `OPEN` | `ACKNOWLEDGED` | Prendre en charge |
| `OPEN`, `ACKNOWLEDGED` | `RESOLVED` | Marquer résolu (`resolved_at` enregistré) |
| `RESOLVED` | `CLOSED` | Clore (définitif) |
| `RESOLVED` | `OPEN` | Rouvrir (`resolved_at` effacé) |
| `CLOSED` | — | Aucun : si le problème revient, les agents créent un nouvel incident |

Un autre passage : `422`. Chaque changement est écrit **deux fois, dans la même transaction** (tout ou rien) :

| Où | Pour qui | Pourquoi |
|---|---|---|
| Table `incident_status_changes` | Membres de l'espace + admin (chronologie) | Historique de l'incident, gardé avec lui |
| Journal d'audit (`INCIDENT_STATUS_CHANGED`) | Admin uniquement | Preuve de sécurité (voir [`audit.md`](audit.md)) |

La chronologie ne lit **jamais** le journal d'audit : il reste réservé à l'administrateur.

## Chronologie du traitement

`GET /api/v1/incidents/{id}/timeline` : les 6 étapes, construites avec les données du backend.

| Étape (`key`) | D'où vient la donnée | États possibles |
|---|---|---|
| `EVENT_RECEIVED` | Premier événement collecté par l'agent 1 (`collected_at`) | `COMPLETED`, `NOT_REACHED` |
| `EXTRACTION` | Premier événement enregistré dans le backend | `COMPLETED`, `NOT_REACHED` |
| `ANALYSIS` | Dernière analyse de l'agent 2 (règles ou LLM) | `COMPLETED`, `PENDING` (incident créé, analyse pas encore reçue) |
| `HUMAN_APPROVAL` | Dernière demande de validation | `COMPLETED` (approuvée), `PENDING`, `FAILED` (refusée ou expirée), `SKIPPED` (analyse sans action sensible), `NOT_REACHED` |
| `NOTIFICATION` | Envois de l'agent 3 (canal et résultat, jamais le destinataire) | `COMPLETED` (au moins un envoi réussi), `PENDING`, `FAILED` (tous échoués), `NOT_REACHED` |
| `HUMAN_HANDLING` | Historique des statuts (`incident_status_changes`) | `COMPLETED` (résolu ou clos), `PENDING` (ouvert ou pris en charge) |

Ce n'est **pas** le workflow LangGraph (nœuds, état de chaque nœud) : ces étapes internes restent chez les agents, et viendront au prochain sprint avec l'équipe IA.

## Pour l'équipe frontend

### 1. Ce qui vient de la maquette, et ce qui n'en vient pas

On travaille avec **nos valeurs** (celles des agents), pas celles de la maquette :

| Maquette | À afficher |
|---|---|
| Status « Investigating », « Remediating », « Triaged » | Nos statuts : `OPEN`, `ACKNOWLEDGED`, `RESOLVED`, `CLOSED` |
| Status « Awaiting approval » | Quand `awaiting_approval` est `true` (badge, à la place ou à côté du statut) |
| Environment `production`, `dev` | `PRODUCTION`, `DEVELOPMENT`, `TEST`, `STAGING`, `UNKNOWN` |
| Source « Prometheus », « Trivy » | `sources` : une **liste** (un incident peut regrouper plusieurs sources) |
| ID `INC-00012` | `id` affiché sur 5 chiffres avec `INC-` |
| Barre `is:open sort:updated-desc` | Un champ texte simple → `search` (numéro, composant ou titre) |
| Cases à cocher, « Export incidents » | **À retirer** : pas d'action groupée, export prévu plus tard |
| « Saved views » | Frontend seul (stockage du navigateur), rien côté backend |
| « Connected sources » (pied de page) | Plus tard |

### 2. Liste et onglets

| Élément | Paramètre |
|---|---|
| Onglet **Open** | `state=open` (`OPEN` + `ACKNOWLEDGED`) |
| Onglet **Closed** | `state=closed` (`RESOLVED` + `CLOSED`) |
| Filtre Source | `source=PROMETHEUS` (liste : `SourceType`) |
| Filtre Environment | `environment=PRODUCTION` |
| Filtre Severity | `severity=CRITICAL` (pas `INFO` : un incident n'est jamais INFO) |
| Filtre Status | `status=ACKNOWLEDGED` |
| « En attente de validation » | `awaiting_approval=1` |
| Recherche | `search=payment`, `search=INC-00012` |
| Tri | `sort_by` (`updated_at`, `last_seen_at`, `first_seen_at`, `severity`, `id`) + `sort_direction` (`asc`, `desc`) |
| Pagination | `page`, `per_page` (10, 25, 50) ; `meta.total`, `meta.from`, `meta.to` pour « Showing 1-8 of 8 » |

Mêmes noms de paramètres que la page des demandes de validation. Valeurs fixes en **MAJUSCULES** : prendre les listes dans l'OpenAPI ou `GET /api/v1/meta/enums`.

### 3. Bandeau et nombres des onglets

`GET /api/v1/incidents/summary` :

```json
{ "data": { "open": 8, "closed": 4, "open_by_severity": { "CRITICAL": 2, "HIGH": 3, "MEDIUM": 3, "LOW": 0 }, "awaiting_approval": 2 } }
```

« 8 active incidents · 2 critical · 3 high · 2 awaiting human approval », et les nombres des onglets Open (8) / Closed (4).

### 4. Boutons de statut

- Afficher **seulement** les boutons listés dans `allowed_transitions`. Liste vide : aucun bouton.
- Après un clic, utiliser la réponse (l'incident à jour) au lieu de recharger toute la page.
- `422` : quelqu'un d'autre a changé le statut entre-temps → recharger l'incident et afficher le message.

### 5. Détail d'un incident

`GET /api/v1/incidents/{id}` renvoie la ligne de la liste, plus :

- `analysis` : dernière analyse de l'agent 2 (`null` tant qu'il n'a rien envoyé) ;
- `approvals` : demandes de validation, avec `can_decide` pour les boutons (la décision passe par `/api/v1/approvals/{id}/decide`) ;
- `events` (50 plus récents) et `events_count` (tous).

### 6. Chronologie (onglet du détail)

- Toujours **6 étapes dans le même ordre** : afficher les 6 cases, avec l'icône de `status` (✅ `COMPLETED`, ⏳ `PENDING`, ❌ `FAILED`, ➖ `SKIPPED`, ⚪ `NOT_REACHED`) et l'heure `at` (à l'heure locale).
- Libellés à traduire côté frontend : `EVENT_RECEIVED` → « Événement reçu », `EXTRACTION` → « Agent 1 · Extraction », `ANALYSIS` → « Agent 2 · Analyse », `HUMAN_APPROVAL` → « Validation humaine », `NOTIFICATION` → « Agent 3 · Notification », `HUMAN_HANDLING` → « Traitement humain ».
- Le bloc « input & output JSON » de la maquette peut afficher `details` (toujours un objet, contenu selon l'étape : voir l'OpenAPI, schéma `IncidentTimelineStage`).
- `HUMAN_HANDLING.details.changes` : qui a pris en charge, résolu, clos, et quand (`changed_by` vaut `null` si l'utilisateur a été supprimé).
- Charger la chronologie **quand l'onglet est ouvert**, et la recharger après un changement de statut.

### 7. Rafraîchissement automatique

Possible (aucune lecture n'est tracée dans l'audit), mais **pas plus d'une fois toutes les 10 secondes**, et seulement quand la page est visible.

### 8. Erreurs

| Code | Signification | Que faire |
|---|---|---|
| `401` | Session expirée | Page de connexion |
| `403` | Pas de rôle, ou incident d'un autre espace | Message « accès réservé » |
| `404` | Incident inexistant | Message « incident introuvable » |
| `422` | Filtre invalide, ou changement de statut refusé | Afficher le message |
