# ADR 0001 : Contrat ÉVÉNEMENT (Agent 1 → Agent 2) en Pydantic v2

- **Statut** : accepté; les écarts listés plus bas restent à confirmer avec l'Agent 1
- **Date** : 25 novembre 2026
- **Auteure** : Aya El Jebari (Agent 2)
- **Code** : `agents/app/contracts/event.py`, `validation.py`, `schemas/event.v1.json`

## Contexte

L'Agent 1 produit des événements normalisés que l'Agent 2 consomme. Le rapport
(Livrable 1, section 6.5, p.50-51) définit leurs champs. Ces données viennent de
sources externes : elles sont **non fiables** et doivent être vérifiées à l'entrée.

## Décision

1. **Un modèle Pydantic v2 unique**, `Event`, partagé par l'Agent 1 (production)
   et l'Agent 2 (consommation).
2. **Listes fermées** (`StrEnum`) pour `source`, `event_type`, `severity`,
   `environment`, `status`, `flags`. Toute valeur hors liste est refusée.
3. **Champs inconnus ignorés** (`extra="ignore"`) : l'Agent 1 peut ajouter un champ
   sans casser l'Agent 2.
4. **Objet immuable** (`frozen=True`) : un événement est un fait passé.
5. **`schema_version` fixé à "1.0"** : une autre version est refusée, pas mal lue.
6. **Dates obligatoirement avec fuseau, converties en UTC.**
7. **`origin_id`** (clé d'idempotence) : non vide, sans aucun blanc, 256 caractères au plus.
8. **`message`** : au moins un caractère non blanc, 4 000 caractères au plus, jamais modifié.
9. **JSON Schema versionné** (`event.v1.json`), vérifié par un test : un changement
   du contrat apparaît toujours dans la Merge Request.
10. **Validation sûre** : `valider_evenement()` est la seule porte d'entrée ; ses
    erreurs ne contiennent jamais la valeur reçue (risque de fuite de secrets).

## Écarts par rapport au rapport (à valider avec l'Agent 1)

| Point | Rapport | Choix retenu | Raison |
|---|---|---|---|
| `severity` | gravité normalisée | **optionnelle** | certaines sources n'en fournissent pas ; l'Agent 2 calcule la criticité |
| `source` | 7 sources | **+ `zap` et `kubernetes`** | cités par le cahier des charges ; une source manquante ferait rejeter ses événements |
| Limite de `message` | non fixée | **4 000 caractères** | protège la base et le contexte du LLM ; l'Agent 1 tronque et pose `TRUNCATED` |
| Limite de `origin_id` | non fixée | **256 caractères** | clé d'idempotence stockée et indexée |

## Alternatives écartées

- **`extra="forbid"`** : plus strict, mais tout ajout de champ par l'Agent 1 casserait l'Agent 2.
- **Supposer UTC pour une date sans fuseau** : une erreur de fuseau fausserait
  silencieusement la corrélation temporelle.
- **Nettoyer automatiquement `message`** (espaces, etc.) : le contrat vérifie, il ne
  transforme pas les données métier.

## Conséquences

- Toute modification du modèle impose de régénérer le schéma
  (`python -m app.contracts.schemas`), sinon la CI échoue.
- L'Agent 1 doit importer ce modèle au lieu d'écrire le sien.
- Couverture : 54 tests (énumérations, modèle, règles, schéma, validation sûre).