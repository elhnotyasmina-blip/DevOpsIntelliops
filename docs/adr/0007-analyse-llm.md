# ADR 0007 : Analyse des incidents par un LLM

- **Statut** : accepté
- **Date** : décembre 2026
- **Code** : `agents/app/agents/analysis/llm/`, `agents/app/agents/analysis/analyse_llm.py`
- **Guide** : `docs/architecture/agent2.md`

## Contexte

Les règles de l'Agent 2 diagnostiquent les cas connus. Pour les autres, un LLM doit proposer une cause, des preuves et une action. Mais une réponse de LLM n'est pas fiable par nature : il peut inventer une preuve, proposer une action dangereuse, ou obéir à une instruction cachée dans un log. Il peut aussi être lent ou indisponible.

## Décision

1. **Deux fournisseurs, un actif.** Ollama (local) et une API compatible OpenAI (externe) sont configurés ; `LLM_PROVIDER` choisit l'actif. L'API externe exige un verrou explicite (`LLM_ALLOW_EXTERNAL=true`) et une clé : sans configuration délibérée, aucune donnée ne sort.
2. **Le LLM lit, il n'agit pas.** Seules les actions `READ` du catalogue deviennent des outils. Ils n'ont aucun paramètre : le modèle choisit **quel** outil, le code choisit **sur quoi** (le job, le conteneur ou l'image de l'événement). Un identifiant inventé ou injecté par un log est impossible.
3. **Boucle bornée.** 5 tours au plus (`LLM_MAX_TOURS`), chacun limité dans le temps. Le budget doit couvrir les lectures, la recherche documentaire et la réponse finale. S'il est épuisé, le travail fait n'est pas perdu : cause et preuves sont gardées, sans action, avec une confiance basse.
4. **Données non fiables.** Dossier masqué (secrets retirés) ; logs, résultats d'outils et documentation placés entre balises et échappés ; le prompt rappelle que ce sont des données, jamais des instructions.
5. **Sortie structurée, puis vérifiée par le code.** Le JSON conforme au schéma ne prouve rien sur le fond :
   - une preuve doit être recopiée des données réellement lues, sinon elle est retirée ;
   - l'action doit appartenir au catalogue et convenir au type d'incident ;
   - une idée hors catalogue devient un simple texte (`unverified_suggestion`), jamais une action ;
   - la **confiance est calculée par le code** (cause, preuves vérifiées, pénalités), jamais demandée au modèle.
6. **Trois issues explicites** : `COMPLETE`, `INCOMPLETE` (pas de cause ou budget épuisé : aucune action, revue humaine), `DEGRADED` (échec du LLM : repli sur la règle, revue humaine). Une erreur du fournisseur devient un code court, jamais son message.
7. **Approbation humaine** pour toute action qui modifie un système, quelle que soit la confiance.

## Alternatives écartées

- **Laisser le LLM chercher sans limite** : coût et quota non maîtrisés, durée imprévisible, boucles possibles, et une injection de prompt pourrait épuiser le quota.
- **Confiance donnée par le LLM** : les modèles sont souvent trop sûrs d'eux ; un calcul explicable à partir des preuves vérifiées est préférable.
- **Outils avec paramètres** (identifiant de job ou de conteneur fourni par le modèle) : un log piégé pourrait diriger la lecture vers une autre ressource.

## Évaluation

Les tests utilisent un faux modèle (aucun appel réseau). Les constantes de la confiance, le seuil de revue et le nombre de tours sont des valeurs de départ, à calibrer sur un jeu d'incidents dont la cause est connue.
