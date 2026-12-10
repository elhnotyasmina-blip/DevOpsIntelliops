"""Type d'incident : type d'événement d'abord, puis composant, INFRASTRUCTURE si inconnu."""

from itertools import product

import pytest

from app.agents.analysis.type_incident import determiner_type
from app.catalogue.models import Component, IncidentType
from app.contracts.event import EventType

TYPES_COMPOSANT = [
    IncidentType.BACKEND,
    IncidentType.FRONTEND,
    IncidentType.INFRASTRUCTURE,
    IncidentType.AI,
]
EVENEMENTIELS = {
    EventType.PIPELINE_FAILURE: IncidentType.PIPELINE,
    EventType.VULNERABILITY: IncidentType.VULNERABILITY,
    EventType.SECURITY_FINDING: IncidentType.VULNERABILITY,
}


def composant(type_: IncidentType) -> Component:
    return Component(id="api", name="API", critical=False, incident_type=type_)


@pytest.mark.parametrize(("evenement", "attendu"), EVENEMENTIELS.items())
@pytest.mark.parametrize("type_composant", TYPES_COMPOSANT)
def test_le_type_d_evenement_l_emporte_sur_le_composant(
    evenement: EventType, attendu: IncidentType, type_composant: IncidentType
) -> None:
    assert determiner_type(evenement, composant(type_composant)) is attendu


@pytest.mark.parametrize(("evenement", "attendu"), EVENEMENTIELS.items())
def test_le_type_d_evenement_s_applique_aussi_au_composant_inconnu(
    evenement: EventType, attendu: IncidentType
) -> None:
    assert determiner_type(evenement, None) is attendu


@pytest.mark.parametrize("evenement", [e for e in EventType if e not in EVENEMENTIELS])
@pytest.mark.parametrize("type_composant", TYPES_COMPOSANT)
def test_sinon_le_type_du_composant(evenement: EventType, type_composant: IncidentType) -> None:
    assert determiner_type(evenement, composant(type_composant)) is type_composant


@pytest.mark.parametrize("evenement", [e for e in EventType if e not in EVENEMENTIELS])
def test_composant_inconnu_donne_infrastructure(evenement: EventType) -> None:
    assert determiner_type(evenement, None) is IncidentType.INFRASTRUCTURE


def test_toute_combinaison_donne_un_type() -> None:
    """Aucun trou : chaque type d'événement, avec chaque composant ou sans, donne un type."""
    for evenement, type_composant in product(EventType, [*TYPES_COMPOSANT, None]):
        cible = composant(type_composant) if type_composant else None
        assert isinstance(determiner_type(evenement, cible), IncidentType)
