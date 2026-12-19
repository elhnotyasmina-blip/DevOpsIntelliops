
import pytest

from app.catalogue.graphe import construire_voisins, distance, sont_lies
from app.catalogue.models import Catalogue


def _composant(identifiant: str, depends_on: list[str]) -> dict[str, object]:
    return{
        "id": identifiant,
        "name": identifiant,
        "critical": False,
        "incident_type": "INFRASTRUCTURE",
        "depends_on": depends_on,
    }


@pytest.fixture
def voisins() -> dict[str, set[str]]:
    catalogue = Catalogue.model_validate(
        {
            "version": 1,
            "components": [
                _composant("frontend", ["backend"]),
                _composant("backend", ["postgres", "redis"]),
                _composant("postgres", ["host"]),
                _composant("redis", ["host"]),
                _composant("host", []),
                _composant("mailer", []),
            ],
        }
    )
    return construire_voisins(catalogue)



def test_voisins_dans_les_deux_sens(voisins: dict[str, set[str]]) -> None:
    assert voisins["postgres"] == {"backend", "host"}
    assert voisins["backend"] == {"frontend", "postgres", "redis"}


def test_composant_isole_sans_voisin(voisins: dict[str, set[str]]) -> None:
    assert voisins["mailer"] == set()


@pytest.mark.parametrize(
    ("depart", "arrivee", "attendu"),
    [
        ("backend", "backend", 0),
        ("backend", "postgres", 1),
        ("postgres", "backend", 1),
        ("frontend", "postgres", 2),
        ("postgres", "redis", 2),
        ("frontend", "host", 3),
    ],
)
def test_distance(voisins: dict[str, set[str]], depart: str, arrivee: str, attendu: int) -> None:
    assert distance(voisins, depart, arrivee) == attendu


@pytest.mark.parametrize(("depart", "arrivee"), [("frontend", "mailer"), ("frontend", "inconnu")])
def test_distance_absente_si_non_relies(
    voisins: dict[str, set[str]], depart: str, arrivee: str
) -> None:
    assert distance(voisins, depart, arrivee) is None


@pytest.mark.parametrize(
    ("depart", "arrivee", "attendu"),
    [
        ("frontend", "postgres", True),
        ("frontend", "host", False),
        ("frontend", "mailer", False),
    ],
)
def test_sont_lies_a_distance_deux(
    voisins: dict[str, set[str]], depart: str, arrivee: str, attendu: bool
) -> None:
    assert sont_lies(voisins, depart, arrivee) is attendu


def test_distance_max_configurable(voisins: dict[str, set[str]]) -> None:
    assert sont_lies(voisins, "frontend", "host", distance_max=3)