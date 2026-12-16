"""Tests de la façade LLMService, du dossier à la vérification (faux LLM)."""

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage

from app.actions.models import CatalogueActions
from app.agents.analysis.correlation import Incident
from app.agents.analysis.llm.conclusion import ECHEC_JSON
from app.agents.analysis.llm.outils import LecteurSimule
from app.agents.analysis.llm.service import ECHEC_FOURNISSEUR, LLMService
from app.catalogue.models import IncidentType
from app.contracts.analyse import Criticality
from app.contracts.event import Environment, Event

from .faux_llm import FauxModele, ModeleEnPanne, demande_outil, faux_modele

LOGS = "DATABASE_URL: postgresql://app@localhost:5432/test"


@pytest.fixture
def incident() -> Incident:
    instant = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
    return Incident(
        id=uuid4(),
        environment=Environment.PRODUCTION,
        composants={"backend"},
        occurrences={"empreinte": 1},
        first_seen=instant,
        last_seen=instant,
    )


def conclusion(**valeurs: Any) -> AIMessage:
    base: dict[str, Any] = {
        "cause_probable": "DATABASE_URL pointe vers localhost au lieu de postgres.",
        "preuves": [LOGS],
        "action_recommandee": "aucune",
        "justification_action": None,
        "action_hors_catalogue": None,
    }
    return AIMessage(json.dumps(base | valeurs))


def service(modele: FauxModele, catalogue: CatalogueActions) -> LLMService:
    return LLMService(
        modele,
        catalogue,
        LecteurSimule({"get_job_logs": LOGS}),
        frozenset({"backend"}),
        3,
        fournisseur="openai",
        nom_modele="openai/gpt-oss-120b",
        seuil=0.7,
    )


def analyser(
    llm: LLMService, evenement: Event, incident: Incident, type_incident: IncidentType
) -> Any:
    return llm.analyser(evenement, incident, type_incident, Criticality.HIGH, ())


def test_chaine_complete_outil_puis_conclusion_verifiee(
    catalogue_actions: CatalogueActions, evenement: Event, incident: Incident
) -> None:
    modele = faux_modele(demande_outil("get_job_logs"), AIMessage("PRÊT"), conclusion())

    resultat = analyser(
        service(modele, catalogue_actions), evenement, incident, IncidentType.PIPELINE
    )

    assert resultat.echec is None
    assert resultat.lectures == 1
    assert resultat.diagnostic is not None
    assert resultat.diagnostic.preuves == (LOGS,)  # trouvée dans le résultat de l'outil
    assert resultat.diagnostic.anomalies == ()


def test_une_preuve_absente_de_tout_ce_qui_a_ete_envoye_est_retiree(
    catalogue_actions: CatalogueActions, evenement: Event, incident: Incident
) -> None:
    modele = faux_modele(AIMessage("PRÊT"), conclusion())  # aucun outil appelé

    resultat = analyser(
        service(modele, catalogue_actions), evenement, incident, IncidentType.PIPELINE
    )

    assert resultat.diagnostic is not None
    assert resultat.diagnostic.preuves == ()
    assert resultat.diagnostic.anomalies == ("preuve_absente",)


def test_type_sans_outil_conclusion_directe(
    catalogue_actions: CatalogueActions, evenement: Event, incident: Incident
) -> None:
    modele = faux_modele(conclusion(preuves=["Job unit-tests failed with exit code 1"]))

    resultat = analyser(
        service(modele, catalogue_actions), evenement, incident, IncidentType.BACKEND
    )

    assert resultat.diagnostic is not None
    assert resultat.lectures == 0


def test_json_non_conforme_deux_fois(
    catalogue_actions: CatalogueActions, evenement: Event, incident: Incident
) -> None:
    modele = faux_modele(AIMessage("PRÊT"), AIMessage("faux"), AIMessage("faux"))

    resultat = analyser(
        service(modele, catalogue_actions), evenement, incident, IncidentType.PIPELINE
    )

    assert resultat.diagnostic is None
    assert resultat.echec == ECHEC_JSON
    assert resultat.tentatives == 2


def test_fournisseur_injoignable_devient_un_code(
    catalogue_actions: CatalogueActions, evenement: Event, incident: Incident
) -> None:
    resultat = analyser(
        service(ModeleEnPanne(messages=iter([])), catalogue_actions),
        evenement,
        incident,
        IncidentType.PIPELINE,
    )

    assert resultat.diagnostic is None
    assert resultat.echec == ECHEC_FOURNISSEUR
