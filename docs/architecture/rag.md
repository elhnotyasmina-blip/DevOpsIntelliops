# Base de connaissances (RAG) de l'Agent 2

La base de connaissances donne à l'analyse par LLM le savoir-faire d'exploitation : symptômes, vérifications, causes, remèdes, erreurs à éviter. Elle **guide** le diagnostic ; elle n'est jamais une preuve. Les preuves viennent uniquement des données réellement lues (logs, état d'un conteneur…).

- Fiches : `agents/knowledge/*.md`
- Code : `agents/app/agents/analysis/rag/` (fiches, encodage, index, recherche)
- Décision : ADR 0008

## Écrire une fiche

Une fiche décrit **un type de panne**. Elle est écrite en **anglais**, comme les documentations officielles et les logs : on garde les termes exacts que la recherche par mots-clés doit retrouver.

Format : un en-tête YAML, un titre, puis **cinq sections obligatoires, dans cet ordre**.

```markdown
---
id: conteneur_oom                      # minuscules, chiffres, _ ; unique
titre: Container killed because it ran out of memory (OOMKilled)
version: 1                             # + 1 à chaque modification du contenu
langue: en
types_incident: [BACKEND, INFRASTRUCTURE]   # filtre de la recherche
sources_evenement: [DOCKER, KUBERNETES]
actions: [get_container_state, update_memory_limit]   # ids de actions.yaml
sources:                               # au moins une source officielle
  - titre: Docker Docs — Resource constraints
    url: https://docs.docker.com/engine/containers/resource_constraints/
    licence: Apache-2.0
    consulte_le: 2026-12-17
---

# Container killed because it ran out of memory (OOMKilled)

## Symptoms
## Checks
## Causes and triggers
## Remediations
## Never do
```

Règles vérifiées au chargement (une fiche invalide bloque l'indexation) :

- sources officielles en `https`, avec licence et date de consultation ;
- les `actions` existent dans le catalogue (`agents/app/actions/actions.yaml`) ;
- les cinq sections sont présentes, dans l'ordre, non vides, 2 000 caractères au plus chacune ;
- pas deux fiches avec le même `id`.

Bonnes pratiques :

- reprendre les faits des sources officielles, sans en inventer ;
- dans `Remediations`, ne proposer comme opération que des actions du catalogue : une commande qui n'y est pas ne sera jamais proposée par l'analyse ;
- `types_incident` décide quand la fiche peut être retrouvée : trop large, elle pollue d'autres incidents ; trop étroit, elle n'est jamais trouvée.

Chaque section devient un passage indexé. Quand l'analyse cite un passage, `rag_sources` indique la fiche (`document`), sa version (`document_version`), la section (`section`) et la pertinence (`score`).

## Indexer

L'indexation est une tâche ponctuelle, comme une migration :

```powershell
docker compose up -d qdrant
docker compose run --rm agents-index
```

- Rien n'a changé (fiches et modèle) : « inchangée », aucun encodage.
- Une fiche ou le modèle a changé : une nouvelle collection est construite à côté, vérifiée, puis l'alias `intelliops_knowledge` bascule dessus en une seule opération. La collection précédente est gardée pour un retour en arrière.
- Un échec n'arrête pas l'Agent 2 : l'analyse continue et indique `rag_status` = `UNAVAILABLE`.

Le premier lancement télécharge le modèle d'embedding (environ 1 Go), gardé ensuite dans le volume `agents_models`. Dans l'image de production, les modèles sont préchargés.

## Comment la recherche fonctionne

1. **Recherche automatique**, avant l'appel au LLM, à partir de la source et du message de l'événement.
2. **Recherche par le modèle** : après avoir lu les données, le LLM peut lancer une recherche avec sa propre question (outil `rechercher_documentation`).

Dans les deux cas :

- le filtre sur le type d'incident est imposé par le code ;
- recherche hybride : le sens (embedding Qwen3) et les mots exacts (BM25), fusionnés par RRF dans Qdrant ;
- seuls les passages dont la similarité cosinus atteint `RAG_SEUIL_COSINUS` sont gardés, `RAG_TOP_K` au plus.

## Lire le résultat dans une analyse

| `rag_status` | Signification | Que faire |
|---|---|---|
| `USED` | des passages ont été cités (voir `rag_sources`) | — |
| `NOT_USED` | des passages ont été trouvés, aucun cité | — |
| `NONE_RELEVANT` | aucune fiche pertinente | écrire ou élargir une fiche |
| `UNAVAILABLE` | documentation en panne (Qdrant, index ou modèle) | consulter les journaux de l'Agent 2 |
| `DISABLED` | RAG désactivé par la configuration | — |
| `NOT_CONSULTED` | analyse par règle, sans LLM | — |

Le compteur `intelliops_agent_rag_searches_total{incident_type, status}` (valeur `NONE_RELEVANT`) et le journal `lacune documentaire` montrent les types d'incident qui manquent de fiches.
