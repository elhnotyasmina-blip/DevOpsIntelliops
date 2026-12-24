# Agent 2 : filtrage et analyse

L'Agent 2 reçoit les événements normalisés par l'Agent 1 et en fait des **incidents analysés** : criticité, cause probable, preuves, action proposée. Il ne fait que proposer : il n'exécute jamais d'action.

- Code : `agents/app/agents/analysis/`
- Contrat produit : **Analyse** (`agents/app/contracts/analyse.py`), décrit dans `docs/contrat-echange.md` (message A)
- Décisions : ADR 0001 (Event), 0002 (catalogue), 0003 (filtrage), 0004 (contrat Analyse), 0006 (empreinte), 0007 (analyse par LLM), 0008 (RAG)

## Le trajet d'un événement

Le traitement est un sous-graphe LangGraph (`graphe.py`). Chaque nœud écrit son résultat dans l'état du graphe.

```
idempotence → empreinte → filtrage → corrélation → criticité → type d'incident
            → classification → analyse par règle → analyse par LLM (si nécessaire)
```

| Nœud | Rôle | Arrêt possible |
|---|---|---|
| `idempotence` | un même événement (`origin_id`) n'est traité qu'une fois | doublon |
| `empreinte` | même problème, même empreinte, malgré les valeurs variables (identifiants, dates) | — |
| `filtrage` | règles YAML : `RETENIR` ou `ECARTER`, avec le motif. Sans règle, l'événement est gardé. Une vulnérabilité KEV n'est jamais écartée | événement écarté |
| `correlation` | compter (même empreinte), rattacher (problème lié, composants voisins dans le catalogue) ou créer un incident. Fenêtre : 30 min depuis le dernier événement, 24 h au plus | — |
| `criticite` | gravité d'origine + facteurs expliqués (`production`, `composant_critique`, `persistance`, `kev`…), plafonnée à `CRITICAL`. Ne redescend pas tant que l'incident est ouvert | — |
| `type_incident` | `BACKEND`, `FRONTEND`, `PIPELINE`, `VULNERABILITY`, `INFRASTRUCTURE` ou `AI` : le backend en déduit l'équipe à prévenir | — |
| `classification` | règles YAML des cas **connus** : cause et action, sans LLM. Choisit la route : règle seule (confiance ≥ 0,8) ou LLM | mise à jour d'un incident existant |
| `analyse_regle` | version 1 de l'analyse par la règle : finale, ou `PRELIMINARY` pour un incident grave qui attend le LLM | route règle |
| `analyse_llm` | analyse par le LLM, avec la documentation (RAG) : version 1, ou version 2 après une préliminaire | — |

Les règles et les catalogues sont des fichiers YAML relus par Merge Request :

| Fichier | Contenu |
|---|---|
| `agents/app/catalogue/components.yaml` | composants surveillés, criticité, dépendances |
| `agents/app/agents/analysis/filtrage/regles.yaml` | règles de filtrage |
| `agents/app/agents/analysis/classification/regles.yaml` | règles des cas connus |
| `agents/app/actions/actions.yaml` | catalogue **fermé** des actions qui peuvent être proposées |
| `agents/knowledge/*.md` | fiches de la base de connaissances (voir `docs/architecture/rag.md`) |

## L'analyse par le LLM

Utilisée quand aucune règle ne connaît le cas avec assez de confiance.

1. **Dossier masqué** : seules les informations utiles au diagnostic partent vers le modèle, après masquage des secrets.
2. **Documentation** : recherche automatique dans la base de connaissances, puis outil de recherche à la disposition du modèle (voir ADR 0008).
3. **Outils de lecture** : le modèle peut demander à lire des données (logs d'un job, état d'un conteneur…). Seules les actions `READ` du catalogue deviennent des outils. Ils n'ont aucun paramètre : le modèle choisit **quel** outil, le code choisit **sur quoi**.
4. **Boucle bornée** : 5 tours au plus (`LLM_MAX_TOURS`), chacun limité par `LLM_TIMEOUT_S`.
5. **Conclusion** en JSON conforme à un schéma, avec une seule reprise si la réponse n'est pas conforme.
6. **Vérification par le code** :
   - chaque preuve doit être recopiée des données réellement lues ;
   - l'action doit appartenir au catalogue et convenir au type d'incident ;
   - les passages de documentation cités doivent avoir été fournis ;
   - la **confiance** est calculée par le code, à partir des preuves vérifiées.

Les issues possibles :

| Statut | Quand | Action proposée | Revue humaine |
|---|---|---|---|
| `COMPLETE` | cause appuyée sur des preuves | oui, si elle passe la vérification | si confiance < seuil (`LLM_CONFIDENCE_THRESHOLD`) ou action à approuver |
| `INCOMPLETE` | pas de cause, ou limite de tours atteinte | jamais | toujours (confiance de 0,5 au plus) |
| `DEGRADED` | le LLM a échoué (réseau, JSON invalide) | repli sur la règle | toujours |

## Garde-fous

- **Catalogue fermé** : une action hors de `actions.yaml` est refusée. Une action qui modifie un système (`WRITE`) exige toujours une approbation humaine.
- **Proposé n'est pas exécuté** : l'Agent 2 ne fait que recommander ; l'exécution passe par l'approbation.
- **Données non fiables** : logs, messages et documentation sont placés entre balises et traités comme des données, jamais comme des instructions.
- **Secrets** : masqués avant tout envoi au LLM. Les messages d'erreur inconnus ne sont jamais journalisés en entier (seul le type de l'erreur l'est).
- **Sortie de données** : l'API externe exige `LLM_ALLOW_EXTERNAL=true` et une clé. Par défaut, seul le fournisseur local (Ollama) est autorisé.

## Configuration

Variables lues par `agents/app/config.py` (valeurs d'exemple dans `.env.example`).

| Variable | Rôle | Défaut |
|---|---|---|
| `LLM_PROVIDER` | fournisseur actif : `ollama` ou `openai` (API compatible OpenAI) | `ollama` |
| `LLM_OLLAMA_BASE_URL`, `LLM_OLLAMA_MODEL` | Ollama | `http://ollama:11434`, `llama3.1:8b` |
| `LLM_EXTERNAL_BASE_URL`, `LLM_EXTERNAL_MODEL`, `LLM_API_KEY` | API externe | vides |
| `LLM_ALLOW_EXTERNAL` | autorise l'envoi de données à l'API externe | `false` |
| `LLM_MAX_TOURS`, `LLM_TIMEOUT_S`, `LLM_TEMPERATURE` | limites de l'appel | `5`, `60`, `0` |
| `LLM_CONFIDENCE_THRESHOLD` | confiance minimale sans revue humaine | `0.7` |
| `QDRANT_URL`, `QDRANT_API_KEY` | base vectorielle | `http://qdrant:6333` |
| `RAG_ACTIVE`, `RAG_OUTIL_ACTIF` | active le RAG ; active l'outil de recherche du LLM | `true`, `true` |
| `RAG_TOP_K`, `RAG_SEUIL_COSINUS` | passages par recherche ; pertinence minimale | `4`, `0.5` |
| `RAG_COLLECTION`, `RAG_EMBEDDING_MODEL`, `RAG_KNOWLEDGE_DIR` | index et modèle d'embedding | voir `config.py` |

## Lancer et vérifier

Depuis `agents/`, avec l'environnement virtuel activé :

```powershell
python -m pytest -q                   # tests (faux LLM, faux Qdrant : aucun appel réseau)
ruff check app tests ; mypy app tests
python -m demo.demo_agent2            # un événement traité par les règles
python -m demo.demo_agent2_llm        # un cas inconnu : LLM, documentation, vérification
```

La démo LLM utilise le fournisseur configuré et, si le RAG est actif, Qdrant (depuis le poste : `QDRANT_URL=http://127.0.0.1:6333`). Les logs de conteneur y sont simulés. Elle affiche les passages retrouvés, ceux que l'analyse cite et `rag_status`.

## Suivi

- Compteur Prometheus `intelliops_agent_rag_searches_total{incident_type, status}` : recherches automatiques par type d'incident et par résultat (`FOUND`, `NONE_RELEVANT` = lacune documentaire, `UNAVAILABLE` = panne).
- Journal `lacune documentaire` (incident, type, composant, source ; jamais le message) : un type d'incident pour lequel aucune fiche n'est pertinente.
