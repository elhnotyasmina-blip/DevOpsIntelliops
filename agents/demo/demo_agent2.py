"""Démonstration de l'Agent 2 avec un seul événement (scénario A : pipeline en échec).

Lancer depuis le dossier agents/ :  python -m demo.demo_agent2

Dans l'ordre réel de la plateforme :
  1. DÉMARRAGE DU WORKER : il charge une fois les règles et les catalogues, construit le graphe.
  2. ARRIVÉE D'UN ÉVÉNEMENT : simulée par un fichier JSON, l'événement tel que le nœud
     Agent 1 le produit après normalisation (la réception et l'inbox sont sautées ici).
  3. TRAITEMENT : le worker valide l'événement et lance le vrai sous-graphe de l'Agent 2 ;
     on affiche ce que chaque nœud écrit, puis l'analyse produite.
"""

import json
from datetime import UTC, date, datetime
from pathlib import Path

from app.actions.chargement import charger_actions
from app.agents.analysis.classification.chargement import charger_classification
from app.agents.analysis.contexte import ContexteAgent2
from app.agents.analysis.correlation import DepotIncidentsMemoire
from app.agents.analysis.filtrage.chargement import charger_regles
from app.agents.analysis.graphe import construire_graphe
from app.agents.analysis.idempotence import DepotIdempotenceMemoire
from app.catalogue.chargement import charger_catalogue
from app.catalogue.graphe import construire_voisins
from app.contracts.validation import valider_evenement

# ---------------------------------------------------------------------------
# 1. DÉMARRAGE DU WORKER : une seule fois, avant tout événement
# ---------------------------------------------------------------------------
print("\n=== 1. DÉMARRAGE DU WORKER ===")
catalogue = charger_catalogue()
regles = charger_regles()  # règles de filtrage
classification = charger_classification()  # règles de classification
actions = charger_actions()  # catalogue fermé des actions
deja_vus = DepotIdempotenceMemoire()  # en production : PostgreSQL
incidents = DepotIncidentsMemoire()  # en production : PostgreSQL
graphe = construire_graphe()
print("Règles et catalogues chargés, mémoires ouvertes, graphe construit. En attente...")

# ---------------------------------------------------------------------------
# 2. ARRIVÉE D'UN ÉVÉNEMENT (simulée) : l'Event produit par le nœud Agent 1
# ---------------------------------------------------------------------------
print("\n=== 2. ÉVÉNEMENT NORMALISÉ (sortie de l'Agent 1, simulée par un fichier) ===")
fichier = Path(__file__).parent / "evenement_scenario_a.json"
donnees = json.loads(fichier.read_text(encoding="utf-8"))
print(json.dumps(donnees, ensure_ascii=False, indent=2))

# ---------------------------------------------------------------------------
# 3. TRAITEMENT : le worker valide l'événement et lance l'Agent 2
# ---------------------------------------------------------------------------
print("\n=== 3. LE WORKER LANCE L'AGENT 2 ===")
evenement = valider_evenement(donnees)  # refuse un événement mal formé
print("Événement valide (contrat Event).")
contexte = ContexteAgent2(  # ce qui est déjà chargé, plus l'heure de ce traitement
    regles=regles,
    deja_vus=deja_vus,
    aujourd_hui=date.today(),
    incidents=incidents,
    voisins=construire_voisins(catalogue),
    critiques=frozenset(
        c.id for c in catalogue.components if c.critical
    ),  # critical: true signifie : « si ce composant tombe, le service s'arrête pour les utilisateurs »
    composants={c.id: c for c in catalogue.components},
    classification=classification,
    actions=actions,
    maintenant=datetime.now(UTC),
)

print("\nCe que chaque nœud de l'Agent 2 écrit dans l'état :")
etat: dict = {}
for etape in graphe.stream(
    {"evenement": evenement}, context=contexte, stream_mode="updates"
):  #  lance le graphe, comme invoke. La différence : au lieu d'attendre la fin et de tout rendre d'un coup, il rend les résultats un nœud à la fois, au fur et à mesure.
    for noeud, ecrit in etape.items():
        ecrit = ecrit or {}
        etat.update(ecrit)
        cles = ", ".join(f"{cle} = {valeur}" for cle, valeur in ecrit.items() if cle != "analyse")
        if "analyse" in ecrit:
            cles = (cles + ", " if cles else "") + "analyse = (voir ci-dessous)"
        print(f"  [{noeud}] {cles or '(rien écrit)'}")

print("\n=== RÉSULTAT : message ANALYSE produit par l'Agent 2 ===")
if "analyse" in etat:
    print(etat["analyse"].model_dump_json(indent=2))
else:
    print("Aucune analyse : événement arrêté ou en attente du LLM.")
