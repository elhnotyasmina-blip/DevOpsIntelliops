"""Résolution d'un nom reçu d'une source (conteneur, pod, service) vers un id du catalogue."""

from .models import Catalogue

COMPOSANT_INCONNU = "UNKNOWN"

def construire_index(catalogue: Catalogue) -> dict[str, str]:
    """Associe chaque id et chaque alias, en minuscules, à l'id du composant."""
    index: dict[str, str] = {}
    for composant in catalogue.components:
        index[composant.id] = composant.id
        for alias in composant.aliases:
            index[alias.lower()] = composant.id
    return index


def resoudre(index: dict[str, str], nom: str) -> str:
    """Id du composant qui porte ce nom, ou COMPOSANT_INCONNU s'il n'est pas au catalogue."""
    return index.get(nom.strip().lower(), COMPOSANT_INCONNU) 