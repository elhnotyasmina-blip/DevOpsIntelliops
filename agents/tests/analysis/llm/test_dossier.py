"""Tests du dossier envoyé au LLM (faits rassemblés et masqués)."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.agents.analysis.correlation import Incident
from app.agents.analysis.llm.dossier import construire_dossier
from app.catalogue.models import IncidentType
from app.contracts.analyse import Criticality, CriticalityReason
from app.contracts.event import Environment, Event

DEBUT = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
FIN = datetime(2026, 12, 2, 9, 20, tzinfo=UTC)

# Faux secrets construits à l'exécution : jamais écrits en entier dans le code,
# pour que gitleaks (CI) ne les prenne pas pour de vrais secrets.
FAUX_MOT_DE_PASSE = "faux" * 3
FAUX_JETON = "glpat-" + "x" * 20


@pytest.fixture
def incident() -> Incident:
    """Un incident ouvert : deux empreintes, 5 événements en 20 minutes."""
    return Incident(
        id=uuid4(),
        environment=Environment.PRODUCTION,
        composants={"backend"},
        occurrences={"empreinte-a": 3, "empreinte-b": 2},
        first_seen=DEBUT,
        last_seen=FIN,
    )


def test_le_dossier_reprend_les_faits_utiles(evenement: Event, incident: Incident) -> None:
    dossier = construire_dossier(
        evenement,
        IncidentType.PIPELINE,
        Criticality.HIGH,
        (CriticalityReason(factor="production", effect=1),),
        incident,
    )

    assert dossier.type_incident is IncidentType.PIPELINE
    assert dossier.criticite is Criticality.HIGH
    assert dossier.raisons_criticite == ("production",)
    assert dossier.composant == "backend"
    assert dossier.message == "Job unit-tests failed with exit code 1"
    assert dossier.occurrences == 5
    assert (dossier.premier_evenement, dossier.dernier_evenement) == (DEBUT, FIN)


def test_un_secret_du_message_est_masque(evenement: Event, incident: Incident) -> None:
    message = f"deploy failed: PGPASSWORD={FAUX_MOT_DE_PASSE} token {FAUX_JETON}"
    piege = evenement.model_copy(update={"message": message})

    dossier = construire_dossier(piege, IncidentType.PIPELINE, Criticality.HIGH, (), incident)

    assert FAUX_MOT_DE_PASSE not in dossier.message
    assert FAUX_JETON not in dossier.message
    assert "[SECRET]" in dossier.message


@pytest.mark.xfail(
    reason="motif absent de la fonction de l'Agent 1 (mot de passe dans une URL), signalé",
    strict=True,
)
def test_un_mot_de_passe_dans_une_url_est_masque(evenement: Event, incident: Incident) -> None:
    message = f"connect failed: postgresql://app:{FAUX_MOT_DE_PASSE}@postgres:5432/test"
    piege = evenement.model_copy(update={"message": message})

    dossier = construire_dossier(piege, IncidentType.PIPELINE, Criticality.HIGH, (), incident)

    assert FAUX_MOT_DE_PASSE not in dossier.message
