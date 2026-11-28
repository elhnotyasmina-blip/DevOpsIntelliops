# ADR 0002 : Catalogue des composants et graphe de dépendances

- **Statut** : accepté ; les points de la dernière section restent à confirmer avec l'équipe
- **Date** : 27 novembre 2026
- **Auteure** : Aya El Jebari (Agent 2)
- **Code** : `agents/app/catalogue/` (`components.yaml`, `models.py`, `chargement.py`, `graphe.py`, `resolution.py`)

## Contexte

Pour corréler les événements, l'Agent 2 doit savoir quels composants de
l'application surveillée dépendent les uns des autres : deux événements sont
liés si leurs composants sont identiques ou reliés par `depends_on` à une
distance ≤ 2 (Livrable 1, section 6.3, p.36). Les sources nomment aussi un même
composant de plusieurs façons (`api`, `API`, `backend`).

## Décision

1. **Le catalogue décrit l'application surveillée**, pas IntelliOps. Les 6
   composants actuels sont un contenu de démonstration, à adapter quand
   l'équipe aura choisi l'application cible.
2. **Fichier YAML versionné** (`version: 1`), lu uniquement avec `yaml.safe_load`.
   Toute modification passe par une Merge Request.
3. **Modèles Pydantic stricts** (`extra="forbid"`, `frozen=True`) : le catalogue
   est écrit par l'équipe, une faute de frappe (`deponds_on`) doit faire échouer
   le chargement au lieu d'être ignorée.
4. **Règles de cohérence** vérifiées au chargement : ids uniques, aucun composant
   ne dépend de lui-même ni d'un composant inconnu, alias uniques, aucun alias
   identique à un id.
5. **`incident_type`** limité à `backend`, `frontend`, `infrastructure`, `ai`
   (valeurs du contrat backend, en minuscules comme les rôles). `pipeline` et
   `vulnerability` viennent du type d'événement, jamais du composant.
6. **Graphe non orienté** : une dépendance relie les deux composants dans les
   deux sens. La distance est calculée par parcours en largeur (BFS) ; la limite
   de 2 est la valeur par défaut, modifiable.
7. **Résolution des noms** par un index construit une fois (id et alias, sans
   tenir compte des majuscules ni des espaces autour). Un nom absent du
   catalogue devient `UNKNOWN`.

## Répartition entre agents

| Élément | Utilisé par |
|---|---|
| Modèles et chargement | les 3 agents |
| Résolution des noms | Agent 1 (remplir `component` avant l'envoi au backend) ; Agent 2 (contrôle) |
| Graphe de dépendances | Agent 2 (corrélation) |
| `critical` | Agent 2 (criticité) |

## Alternatives écartées

- **`extra="ignore"`** (choix fait pour l'Event) : adapté à des données venant
  d'un autre agent, pas à un fichier de configuration où une erreur doit se voir.
- **Refuser les cycles de dépendances** : le parcours en largeur les gère sans
  boucler, et deux services peuvent réellement dépendre l'un de l'autre.
- **Graphe orienté seulement** : une panne de `postgres` touche `backend`, et une
  erreur de `backend` peut venir de `postgres` ; les deux sens comptent.
- **Recherche approximative des noms** (`back` → `backend`) : risque de rattacher
  un événement au mauvais composant sans que personne ne le voie.

## Conséquences

- Ajouter un composant ou un alias = modifier `components.yaml` par Merge Request ;
  les tests vérifient la cohérence.
- Un composant `UNKNOWN` est corrélé sans le graphe (environnement, temps, empreinte).

## Points à confirmer

- L'application que la démo va surveiller, et les valeurs de `critical`.
- Avec l'Agent 1 : `component` contient l'id du catalogue ; la traduction est
  faite par l'Agent 1 (il peut utiliser `resolution.py`) ; le nom brut est gardé
  dans `payload.raw_component` ; l'Agent 2 refait le contrôle.
- Les noms réellement envoyés par chaque source (conteneurs Docker, pods
  Kubernetes, labels Prometheus), pour compléter les alias ou ajouter une règle
  de nettoyage.