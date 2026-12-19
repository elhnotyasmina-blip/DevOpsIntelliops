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

## Alignement sur contrat-echange.md (backend) et propositions

Le contrat interne (Agent 1 → Agent 2) reprend le vocabulaire du contrat externe
`docs/contrat-echange.md`, pour éviter toute traduction entre agents et backend.

| Point | Choix retenu | Statut |
|---|---|---|
| Sources, champs `payload`, `log_level` | repris du backend | aligné |
| Écriture des valeurs | MAJUSCULES partout | **proposé au backend** pour `environment` |
| `environment` | `DEVELOPMENT`, `TEST`, `STAGING`, `PRODUCTION`, `UNKNOWN` | `DEVELOPMENT`, `STAGING` et `UNKNOWN` **proposés au backend** |
| `event_type` | types du backend + `SECURITY_FINDING`, `SERVICE_DOWN`, `AUTH_FAILED`, `UNKNOWN` | **proposé au backend** (précision nécessaire aux règles de l'Agent 2) |
| `severity` | obligatoire, avec `INFO` | `INFO` **proposé au backend** (nécessaire au filtrage) |
| `status` | renommé `source_status` (état à la source) | distinct du statut de traitement du backend |
| `origin_id` | clé d'idempotence stable | **proposé au backend** (l'`id` créé par l'Agent 1 ne détecte pas les doublons) |
| `fingerprint` | calculé par l'Agent 2 (décision Agent 1 / Agent 2) |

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