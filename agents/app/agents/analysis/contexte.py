"""Contexte d'exécution du sous-graphe : les outils des nœuds (jamais dans l'état)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from ...actions.models import CatalogueActions
from ...catalogue.models import Component
from .classification.models import FichierClassification
from .correlation import DepotIncidents
from .filtrage.models import FichierRegles
from .idempotence import DepotIdempotence
from .llm.service import LLMService


def horloge_utc() -> datetime:
    """L'heure réelle, en UTC : l'horloge du worker."""
    return datetime.now(UTC)


@dataclass(frozen=True)
class ContexteAgent2:
    """Ce dont les nœuds ont besoin pour travailler. Fourni à chaque invoke."""

    regles: FichierRegles
    deja_vus: DepotIdempotence
    incidents: DepotIncidents
    voisins: dict[str, set[str]]  # graphe des composants du catalogue
    critiques: frozenset[str]  # id des composants critical du catalogue
    composants: dict[str, Component]  # catalogue par id (type d'incident)
    classification: FichierClassification  # règles de classification
    actions: CatalogueActions  # catalogue fermé des actions
    horloge: Callable[[], datetime]  # lue à chaque nœud : le contexte vit tout le worker
    llm: LLMService | None = None  # None : pas de LLM configuré, la route LLM s'arrête
