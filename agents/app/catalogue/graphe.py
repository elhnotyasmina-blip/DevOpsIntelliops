"""Graphe des dépendances entre les composants du catalogue."""

from collections import deque

from .models import Catalogue

DISTANCE_MAX_PAR_DEFAUT = 2


def construire_voisins(catalogue: Catalogue) -> dict[str, set[str]]:
    """Voisins directs de chaque composant, dans les deux sens de la dépendance."""
    voisins: dict[str, set[str]] = {composant.id: set() for composant in catalogue.components}
    for composant in catalogue.components:
        for dependance in composant.depends_on:
            voisins[composant.id].add(dependance)
            voisins[dependance].add(composant.id)
    return voisins


def distance(voisins: dict[str, set[str]], depart: str, arrivee: str) -> int | None:
    """Plus petit nombre de liens entre deux composants, ou None s'ils ne sont pas reliés."""
    if depart not in voisins or arrivee not in voisins:
        return None

    deja_vus = {depart}
    a_visiter = deque([(depart, 0)])
    while a_visiter:
        courant, nb_liens = a_visiter.popleft()
        if courant == arrivee:
            return nb_liens
        for voisin in voisins[courant]:
            if voisin not in deja_vus:
                deja_vus.add(voisin)
                a_visiter.append((voisin, nb_liens + 1))
    return None


def sont_lies(
    voisins: dict[str, set[str]],
    composant_a: str,
    composant_b: str,
    distance_max: int = DISTANCE_MAX_PAR_DEFAUT,
) -> bool:
    """Vrai si les deux composants sont à une distance inférieure ou égale à distance_max."""
    nb_liens = distance(voisins, composant_a, composant_b)
    return nb_liens is not None and nb_liens <= distance_max