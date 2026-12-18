"""Tests de la question de recherche construite à partir du dossier."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.agents.analysis.correlation import Incident
from app.agents.analysis.llm.documentation import question_recherche
from app.agents.analysis.llm.dossier import Dossier, construire_dossier
from app.catalogue.models import IncidentType
from app.contracts.analyse import Criticality
from app.contracts.event import Environment, Event, Source

MOMENT = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


@pytest.fixture
def dossier() -> Dossier:
    return Dossier(
        type_incident=IncidentType.INFRASTRUCTURE,
        criticite=Criticality.HIGH,
        raisons_criticite=("production",),
        environnement=Environment.PRODUCTION,
        source=Source.DOCKER,
        composant="payments-worker",
        message="Container OOMKilled, exit code 137, restarting",
        occurrences=3,
        premier_evenement=MOMENT,
        dernier_evenement=MOMENT,
    )


def test_la_question_reprend_la_source_et_le_message(dossier: Dossier) -> None:
    assert question_recherche(dossier) == "docker: Container OOMKilled, exit code 137, restarting"


def test_la_question_ne_contient_que_ce_qui_aide_a_chercher(dossier: Dossier) -> None:
    """Le composant, le type et la criticité dilueraient la question."""
    question = question_recherche(dossier).lower()

    assert "payments-worker" not in question
    assert "infrastructure" not in question
    assert "high" not in question


def test_espaces_et_retours_a_la_ligne_ramenes_a_un_espace(dossier: Dossier) -> None:
    multiligne = replace(dossier, message="OOMKilled\n  exit code 137\t restarting")

    assert question_recherche(multiligne) == "docker: OOMKilled exit code 137 restarting"


def test_source_en_mots(dossier: Dossier) -> None:
    linux = replace(dossier, source=Source.LINUX_LOGS)

    assert question_recherche(linux).startswith("linux logs: ")


def test_un_secret_de_l_evenement_n_arrive_jamais_dans_la_question(evenement: Event) -> None:
    """La question part du dossier masqué, jamais de l'événement brut."""
    faux_jeton = "glpat-" + "x" * 20  # construit à l'exécution (gitleaks)
    piege = evenement.model_copy(update={"message": f"push refused, token {faux_jeton}"})
    incident = Incident(
        id=uuid4(),
        environment=Environment.PRODUCTION,
        composants={"backend"},
        occurrences={"empreinte": 1},
        first_seen=MOMENT,
        last_seen=MOMENT,
    )

    dossier = construire_dossier(piege, IncidentType.PIPELINE, Criticality.HIGH, (), incident)

    assert faux_jeton not in question_recherche(dossier)
    assert "push refused" in question_recherche(dossier)
