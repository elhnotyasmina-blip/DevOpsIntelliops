# ADR 0004 : Contrat Analyse (Agent 2 → backend et Agent 3) et catalogue d'actions

- **Statut** : accepté ; à transmettre au backend et à l'Agent 3 (voir plus bas)
- **Date** : 30 novembre 2026
- **Mise à jour** : 21 décembre 2026 (contrat 1.1 : `rag_status`, `unverified_suggestion`)
- **Auteure** : Aya El Jebari (Agent 2)
- **Code** : `agents/app/contracts/analyse.py`, `validation.py`,
  `schemas/analyse.v1.json`, `schemas/exemples/` ; `agents/app/actions/`

## Contexte

Le cahier des charges demande à l'Agent 2 de produire « un incident clair avec sa
criticité (LOW, MEDIUM, HIGH, CRITICAL) », de regrouper les événements liés et de
fournir une information exploitable par l'équipe IT : service, cause probable,
action, sources. Il impose aussi des garde-fous : réponse du LLM en JSON validé,
seuil de confiance, validation humaine d'une action sensible (action, risque,
preuve) et traçabilité.

Le LLM peut être lent (Ollama sur CPU). Pour un incident HIGH ou CRITICAL, une
première analyse par règles est envoyée tout de suite, puis l'analyse complète :
un même incident peut donc avoir plusieurs versions d'analyse.

## Décision

Chaque message est une analyse complète d'un incident, jamais un simple
changement. Une analyse envoyée n'est jamais modifiée (modèle `frozen`) : une
nouvelle version la suit. Le destinataire garde la version la plus grande.

| Groupe | Champs |
|---|---|
| Enveloppe | `schema_version` ; `incident_id` (UUID créé par l'Agent 2) ; `version` (≥ 1) ; `created_at` ; `trace_id` ; `config_version` |
| Incident | `title` ; `type` (6 types) ; `environment` ; `components` (1 à 10) ; `event_ids` (10 derniers au plus) ; `stats` (`events_count`, `first_seen`, `last_seen`) |
| Criticité | `criticality` (LOW à CRITICAL) ; `source_severity` ; `criticality_reasons` (`factor`, `effect` de -3 à 3) |
| Analyse | `analysis_status` (`PRELIMINARY`, `COMPLETE`, `DEGRADED`, `INCOMPLETE`) ; `method` (`RULE`, `LLM`) ; `summary` ; `probable_cause` ; `evidence` ; `confidence` (0 à 1) ; `human_review_required` |
| Action | `recommended_action` (facultative) : `action_id`, `target`, `justification`, `risk`, `requires_approval` ; `unverified_suggestion` (facultative : idée du LLM hors catalogue, texte à lire, jamais une action) |
| IA | `rag_sources` (`document`, `document_version`, `section`, `score` ; seulement les passages cités) ; `rag_status` (`USED`, `NOT_USED`, `NONE_RELEVANT`, `UNAVAILABLE`, `DISABLED`, `NOT_CONSULTED`) ; `llm_meta` (`provider`, `model`, `attempts`, `failure_cause`) |
| Mise à jour | `changes_from_previous` (`CRITICALITY`, `ACTION`, `APPROVAL`) |

### Versions

1. `incident_id` est créé par l'Agent 2, car c'est lui qui corrèle les événements
   et décide qu'un incident existe.
2. La version 1 est **soit `PRELIMINARY`** (par règles, seulement si la criticité
   est HIGH ou CRITICAL et que le LLM est prévu), **soit déjà finale** (LOW ou
   MEDIUM, ou analyse par règles seules). Une version 2 n'existe que derrière une
   version `PRELIMINARY`. Aucun incident ne reste `PRELIMINARY`.
3. `changes_from_previous` est absent en version 1, obligatoire ensuite (liste
   vide si rien n'a changé).
4. La criticité d'une version n'est jamais inférieure à celle de la précédente ;
   seul un humain peut la baisser. Règle appliquée par le nœud qui produit la
   version (elle demande la version précédente), pas par le modèle.

### Deux notions à ne pas confondre

- `requires_approval` porte sur **l'action** : il vient du catalogue d'actions
  (une action qui modifie un système exige une approbation humaine).
- `human_review_required` porte sur **la fiabilité de l'analyse** : obligatoire
  si l'analyse est `DEGRADED` ou `INCOMPLETE`.

Les deux sont indépendants : une analyse fiable peut proposer une action soumise
à approbation, et une analyse douteuse peut ne proposer qu'une lecture de logs.

### Règles de cohérence (vérifiées par le modèle et par les tests)

| Règle | Raison |
|---|---|
| Action de risque HIGH ou CRITICAL ⇒ `requires_approval` | minimum non négociable, quel que soit le catalogue |
| `last_seen` ≥ `first_seen` | statistiques cohérentes |
| Composant = id du catalogue ou `UNKNOWN` | pas de nom inventé |
| `method = LLM` ⇒ `confidence` et `llm_meta` | garde-fou « seuil de confiance » |
| `method = RULE` avec `llm_meta` ⇒ `DEGRADED` ou `INCOMPLETE` | trace d'un LLM qui a échoué |
| `DEGRADED` ⇒ `llm_meta.failure_cause` | on sait pourquoi le LLM a échoué |
| `INCOMPLETE` ⇒ aucune action | rien d'exploitable à proposer |
| `DEGRADED` ou `INCOMPLETE` ⇒ `human_review_required` | analyse non fiable |
| `PRELIMINARY` ⇒ `method = RULE` et `version = 1` | définition de la préliminaire |
| `PRELIMINARY` ⇒ aucune action soumise à approbation | la demande d'approbation part avec une version finale |
| Version 1 ⇒ pas de `changes_from_previous` ; version > 1 ⇒ obligatoire | l'Agent 3 sait s'il doit notifier |
| Nombre d'`event_ids` ≤ `stats.events_count` | statistiques cohérentes |

Ces règles **ne sont pas** dans le JSON Schema (il ne décrit que les champs et
leurs valeurs). Le backend doit les connaître : elles sont dans « À transmettre ».

### Casse et codes

- Toutes les valeurs d'énumération sont en MAJUSCULES, comme le contrat Event
  et comme le backend depuis son commit `522cec5` (29 novembre) : `HIGH`,
  `RULE`, `PRELIMINARY`, `PIPELINE`. Le nom des membres suit chaque langage
  (PHP `Rule`, Python `RULE`).
- Les codes produits par l'Agent 2 (`factor`, `action_id`, `provider`,
  `failure_cause`) sont en snake_case (`^[a-z][a-z0-9_]*$`).
- `Criticality` a un rang de 1 (LOW) à 4 (CRITICAL), comme `Severity::rank()` du
  backend, et une méthode `au_moins()`. On ne compare jamais deux criticités
  avec `<` : `"HIGH" < "LOW"` est vrai en comparaison de textes.

### Validation sûre

`valider_analyse()` lève `AnalyseInvalide`, qui ne contient que le champ fautif
et la règle, jamais la valeur reçue (elle pourrait contenir un secret ou un
texte injecté).

### Versionnement du contrat

- Changement compatible (version mineure, `1.x`) : ajouter un champ facultatif,
  ajouter une valeur à une énumération côté consommateur, restreindre ce que
  l'Agent 2 produit.
- Changement cassant (version majeure, `2.0`) : retirer ou renommer un champ,
  rendre un champ obligatoire, retirer une valeur.
- Le JSON Schema est généré depuis le modèle (`python -m app.contracts.schemas`)
  et un test vérifie qu'ils ne divergent pas. Les exemples de `schemas/exemples/`
  (v1 préliminaire, v2 complète, v2 dégradée) servent de référence et de données
  de test.

## Catalogue fermé des actions

L'Agent 2 n'exécute rien : il **recommande** une action prise dans une liste
fermée (`agents/app/actions/actions.yaml`), modifiée seulement par Merge Request.

| Action | Effet | Risque | Types d'incident |
|---|---|---|---|
| `get_job_logs` | lecture | LOW | PIPELINE |
| `retrigger_pipeline` | modification | HIGH | PIPELINE |
| `get_image_info` | lecture | LOW | VULNERABILITY |
| `redeploy_image` | modification | HIGH | VULNERABILITY |
| `get_container_logs` | lecture | LOW | BACKEND, FRONTEND, INFRASTRUCTURE, AI |
| `restart_service` | modification | HIGH | BACKEND, FRONTEND, INFRASTRUCTURE, AI |

Règles :

1. `requires_approval` est **déduit** de l'effet (`WRITE` ⇒ approbation), jamais
   écrit à la main. Une lecture est de risque LOW ; une modification est au
   moins MEDIUM.
2. La proposition (règles ou LLM) ne donne que `action_id`, `target` et
   `justification`. `construire_action()` prend le risque et l'approbation dans
   le catalogue : **le LLM ne peut pas les choisir** (la fonction n'a pas de
   paramètre `risk`).
3. Une proposition est refusée (`ActionRefusee`) si l'action est hors catalogue,
   prévue pour un autre type d'incident, ou si la cible n'est pas un composant
   du catalogue. Le message d'erreur ne recopie jamais le texte proposé.
4. Le fichier est lu avec `yaml.safe_load`, puis validé par Pydantic (champ
   inconnu refusé, id en double refusé). Il ne contient aucune commande.

Approuvé ≠ exécuté ≠ résolu : l'exécution et sa vérification relèvent du graphe
d'approbation (bloc 05).

## Écarts avec le rapport (Livrable 1, section 6.5.3, p.52-55, et section 6.3)

| Rapport | Choix | Raison |
|---|---|---|
| `analysis_status` (3 valeurs) | gardé, + `PRELIMINARY` | règle des deux versions |
| `analyzed_by` (RULES, RULES_LLM) | remplacé par `method` | valeurs codées par le backend (`RULE`, `LLM`) |
| `recommended_actions` (liste) | remplacé par `recommended_action` | une seule demande d'approbation par incident |
| `update_reason` | remplacé par `changes_from_previous` | l'Agent 3 sait directement s'il doit notifier |
| `status` (OPEN, ACTION_EXECUTED…) | retiré | cycle de vie de l'incident, géré par le backend et le graphe d'approbation |
| `previous_criticality` | retiré | se déduit de la version précédente |
| `category` | retiré | doublon de `type` |
| Catalogue avec commandes paramétrées (R6, p.50-51) | sans commande ni `parameters` | l'Agent 2 n'exécute rien ; reporté au bloc 05 |
| « Analyse complète = règles + LLM valides » | une analyse par règles seules peut être `COMPLETE` | un incident LOW ou MEDIUM n'a pas toujours besoin du LLM |

## À transmettre au backend et à l'Agent 3

Fichiers envoyés : `analyse.v1.json` et les 3 exemples. L'adaptation de leur
code reste à leur charge.

- **Backend** :
  - une colonne pour l'`incident_id` de l'Agent 2 (l'id actuel est un nombre
    attribué par Laravel) ; `version` (garder la plus grande, conserver
    l'historique) ; `analysis_status` ; afficher « analyse préliminaire » ;
  - les règles de cohérence ci-dessus (absentes du JSON Schema) ;
  - `source_severity` peut valoir `UNKNOWN`, absent de leur `Severity`, à
    prévoir s'ils stockent ce champ. (`Environment` : les 5 valeurs des
    contrats sont déjà adoptées par le backend, commit `522cec5`.)
- **Agent 3** : importe directement le modèle `Analyse`. La version 1 est
  toujours notifiée ; une version suivante seulement si `changes_from_previous`
  n'est pas vide. Question ouverte : la demande d'approbation est-elle un
  message séparé ?

## Reporté (décidé, implémenté plus tard)

- Bloc 04 (règles) : la `confidence` d'une analyse par règles ; le repli de la
  version 1 sur une action de lecture du catalogue quand elle existe.
- Bloc 06 (LLM) : une action refusée par le catalogue est enregistrée comme
  lacune et met `human_review_required` à vrai ; au-delà d'un seuil, une
  proposition d'ajout est envoyée à un humain, qui l'ajoute par Merge Request.
  Jamais d'ajout automatique au catalogue.
