"""Contexte d'exécution du sous-graphe : les outils des nœuds (jamais dans l'état)."""

from dataclasses import dataclass
from datetime import date, datetime

from ...actions.models import CatalogueActions
from ...catalogue.models import Component
from .classification.models import FichierClassification
from .correlation import DepotIncidents
from .filtrage.models import FichierRegles
from .idempotence import DepotIdempotence
from .llm.service import LLMService


@dataclass(frozen=True)
class ContexteAgent2:
    """Ce dont les nœuds ont besoin pour travailler. Fourni à chaque invoke."""

    regles: FichierRegles
    deja_vus: DepotIdempotence
    aujourd_hui: date
    incidents: DepotIncidents
    voisins: dict[str, set[str]]  # graphe des composants du catalogue
    critiques: frozenset[str]  # id des composants critical du catalogue
    composants: dict[str, Component]  # catalogue par id (type d'incident)
    classification: FichierClassification  # règles de classification
    actions: CatalogueActions  # catalogue fermé des actions
    maintenant: datetime  # date de création des analyses (fixe dans les tests)
    llm: LLMService | None = None  # None : pas de LLM configuré, la route LLM s'arrête
