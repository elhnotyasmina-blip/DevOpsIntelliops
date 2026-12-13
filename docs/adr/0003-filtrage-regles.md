# ADR 0003 : Filtrage des événements par règles déclaratives

- **Statut** : accepté ; les points de la dernière section restent à confirmer avec l'équipe
- **Date** : 28 novembre 2026
- **Auteure** : Aya El Jebari (Agent 2)
- **Code** : `agents/app/agents/analysis/filtrage/` (`regles.yaml`, `models.py`, `chargement.py`, `moteur.py`)

## Contexte

L'Agent 2 reçoit tous les événements normalisés par l'Agent 1. Une partie n'appelle
aucune action (événements informatifs) et ne doit pas coûter une analyse ni un appel
au LLM. Le rapport demande de filtrer le non pertinent sans suppression silencieuse :
un événement écarté est conservé avec sa raison, une vulnérabilité KEV n'est jamais
filtrée, dans le doute on garde, et toute exception expire (Livrable 1, section 6.3,
p.34-35).

## Décision

1. **Règles dans un fichier YAML versionné** (`regles.yaml`, `version: 1`), lu
   uniquement avec `yaml.safe_load` par un chargeur isolé (`charger_regles()`), pour
   pouvoir le remplacer plus tard par une configuration envoyée par Laravel. Toute
   modification passe par une Merge Request.
2. **Modèles Pydantic stricts** (`extra="forbid"`, `frozen=True`) : une règle a un id
   `F-NNN` unique, une version ≥ 1, au moins une condition, une décision (`ECARTER` ou
   `RETENIR`), un motif non vide et une date d'expiration facultative.
3. **Ordre de décision** :
   1. vulnérabilité KEV (`payload["kev"] is True`) : RETENU. Le contrôle est dans le
      code, aucune règle ne peut le contourner ;
   2. sinon, règles lues de haut en bas ; une règle expirée est ignorée ; la première
      règle dont toutes les conditions correspondent (ET) décide ;
   3. sinon : RETENU (dans le doute, on garde).
4. **Trace de chaque décision** : décision, motif, id et version de la règle (ou
   aucune), version du fichier de règles. Elle sera reprise dans l'ANALYSE.
5. **Fonction pure** : `filtrer(evenement, regles, aujourd_hui)` ne lit aucun fichier
   et ne lit pas l'horloge ; la date est passée en paramètre, les tests sont
   reproductibles.
6. **Contrôle avec le catalogue au chargement** : le composant d'une règle respecte le
   format des ids du catalogue (`MOTIF_ID` importé, pas recopié) et doit exister dans
   le catalogue. Une règle qui vise un composant inconnu ne correspondrait jamais à
   rien : le chargement échoue.
7. **Politique actuelle** : les événements de sécurité (`AUTH_FAILED`,
   `SECURITY_FINDING`, `VULNERABILITY`) sont toujours retenus, placés avant la règle
   générale ; les événements `INFO` sont écartés.
8. **Hors du filtrage** : les doublons (même événement reçu deux fois) relèvent de
   l'idempotence et de l'empreinte ; les répétitions d'un même problème relèvent de la
   corrélation.

## Alternatives écartées

- **Chaîne de classes** (`DuplicateFilter → LogLevelFilter → KnownTestFilter`,
  Livrable 1, section 7.3, p.6-7) : ajouter une règle demande du code Python, la
  relecture est plus difficile et la trace (id, version) est à construire. Cette
  description contredit celle de la section 6.3 (moteur YAML) ; la section 6.3 est
  retenue. Le principe de la chaîne reste vrai au niveau du graphe : idempotence,
  filtrage et corrélation peuvent chacun arrêter le traitement.
- **Règles écrites en Python** : chaque changement de politique deviendrait un
  changement de code.
- **KEV géré par une règle YAML** : une modification du fichier pourrait le
  désactiver.
- **Écarter selon la gravité seule** : 500 échecs de connexion notés `INFO` sont une
  attaque ; c'est pourquoi les règles de sécurité passent avant la règle `INFO`.
- **Contrôle `if payload.get("kev")`** : la chaîne `"false"` serait considérée comme
  vraie ; seul le booléen `True` est accepté.

## Conséquences

- Ajouter ou modifier une règle = modifier `regles.yaml` par Merge Request, en
  augmentant sa `version` ; les tests vérifient le chargement.
- L'ordre des règles compte : une règle `RETENIR` doit être placée avant la règle
  générale qu'elle protège.
- Une exception temporaire (maintenance) porte une date `expire_le` ; elle est
  valable jusqu'à ce jour inclus, puis ignorée sans intervention.

## Points à confirmer

- Avec l'Agent 1 : le nom et le type du champ KEV (`payload["kev"]`, booléen).
- Avec l'équipe : la politique F-001 à F-010, et deux candidates (environnement
  `DEVELOPMENT` + `LOW` → écarter ; `QUALITY_ISSUE` + `LOW` → écarter).
- Où sont conservés les événements écartés (mémoire de l'Agent 2 et/ou envoi à
  Laravel pour le tableau de bord).
- Rendre `expire_le` et un auteur obligatoires pour les exceptions (comme les silences
  d'Alertmanager).