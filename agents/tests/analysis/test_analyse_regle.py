"""Analyse par la règle : version 1 COMPLETE, PRELIMINARY, ou rien (on attend le LLM)."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.actions.chargement import charger_actions
from app.agents.analysis.analyse_regle import SANS_REGLE, SUITE_LLM, construire_analyse_regle
from app.agents.analysis.classification.models import Diagnostic
from app.agents.analysis.classification.moteur import ResultatClassification
from app.agents.analysis.classification.routage import Route
from app.agents.analysis.correlation import Incident
from app.catalogue.models import Catalogue, IncidentType
from app.contracts.analyse import Analyse, AnalysisStatus, Criticality, Method, RagStatus
from app.contracts.event import Event

MAINTENANT = datetime(2026, 11, 20, 10, 16, tzinfo=UTC)


def resultat(action: str | None = "get_job_logs", confiance: float = 0.8) -> ResultatClassification:
    """Le diagnostic d'une règle, comme le rend le moteur."""
    return ResultatClassification(
        diagnostic=Diagnostic(
            cause="Un job du pipeline a échoué.",
            action=action,
            justification="Les logs du job montrent l'erreur." if action else None,
            confiance=confiance,
        ),
        source="Documentation GitLab CI/CD, logs des jobs",
        regle_id="C-002",
        regle_version=2,
        revision_fichier=1,
    )


@pytest.fixture
def incident(evenement: Event) -> Incident:
    """Incident de 3 événements (2 empreintes) ouvert par l'événement du scénario A."""
    return Incident(
        id=uuid4(),
        environment=evenement.environment,
        composants={"backend"},
        occurrences={"a" * 64: 2, "b" * 64: 1},
        first_seen=evenement.timestamp,
        last_seen=evenement.timestamp,
        event_ids=[evenement.id],
    )


def analyser(
    evenement: Event,
    incident: Incident,
    catalogue: Catalogue,
    *,
    resultat_: ResultatClassification | None,
    route: Route,
    criticite: Criticality = Criticality.MEDIUM,
    type_incident: IncidentType = IncidentType.PIPELINE,
) -> Analyse | None:
    """Appelle la fonction avec des valeurs par défaut ; on change seulement l'utile."""
    return construire_analyse_regle(
        evenement=evenement,
        incident=incident,
        criticite=criticite,
        raisons=(),
        type_incident=type_incident,
        resultat=resultat_,
        route=route,
        actions=charger_actions(),
        cibles_connues=frozenset(c.id for c in catalogue.components),
        config_version=1,
        maintenant=MAINTENANT,
    )


def test_regle_suffisante_analyse_complete(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    analyse = analyser(evenement, incident, catalogue, resultat_=resultat(), route=Route.REGLE)

    assert analyse is not None
    assert (analyse.version, analyse.analysis_status, analyse.method) == (
        1,
        AnalysisStatus.COMPLETE,
        Method.RULE,
    )
    assert analyse.probable_cause == "Un job du pipeline a échoué."
    assert analyse.confidence == 0.8
    assert analyse.recommended_action is not None
    assert (analyse.recommended_action.action_id, analyse.recommended_action.target) == (
        "get_job_logs",
        "backend",
    )
    assert analyse.recommended_action.requires_approval is False
    assert analyse.evidence == (
        "Règle C-002 (v2). Référence : Documentation GitLab CI/CD, logs des jobs",
    )
    assert analyse.human_review_required is False


def test_reprend_l_incident(evenement: Event, incident: Incident, catalogue: Catalogue) -> None:
    analyse = analyser(evenement, incident, catalogue, resultat_=resultat(), route=Route.REGLE)

    assert analyse is not None
    assert analyse.incident_id == incident.id
    assert analyse.event_ids == (evenement.id,)
    assert analyse.components == ("backend",)
    assert analyse.stats.events_count == 3
    assert analyse.trace_id == evenement.trace_id
    assert analyse.created_at == MAINTENANT


@pytest.mark.parametrize("criticite", [Criticality.HIGH, Criticality.CRITICAL])
def test_grave_avec_llm_prevu_analyse_preliminaire(
    evenement: Event, incident: Incident, catalogue: Catalogue, criticite: Criticality
) -> None:
    """Règle pas assez sûre (0,6) : la v1 part tout de suite, le LLM fera la v2."""
    analyse = analyser(
        evenement,
        incident,
        catalogue,
        resultat_=resultat(confiance=0.6),
        route=Route.LLM,
        criticite=criticite,
    )

    assert analyse is not None
    assert analyse.analysis_status is AnalysisStatus.PRELIMINARY
    assert analyse.probable_cause == "Un job du pipeline a échoué."


def test_grave_sans_regle_preliminaire_sans_cause(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    """Cas inconnu mais grave : l'équipe est prévenue tout de suite, sans cause inventée."""
    analyse = analyser(
        evenement, incident, catalogue, resultat_=None, route=Route.LLM, criticite=Criticality.HIGH
    )

    assert analyse is not None
    assert analyse.analysis_status is AnalysisStatus.PRELIMINARY
    assert analyse.summary.endswith(f"{SANS_REGLE} {SUITE_LLM}")
    assert (analyse.probable_cause, analyse.confidence, analyse.recommended_action) == (
        None,
        None,
        None,
    )
    assert analyse.evidence == ()


@pytest.mark.parametrize("criticite", [Criticality.LOW, Criticality.MEDIUM])
def test_peu_grave_avec_llm_prevu_rien(
    evenement: Event, incident: Incident, catalogue: Catalogue, criticite: Criticality
) -> None:
    """LOW ou MEDIUM : pas de préliminaire, on attend le LLM."""
    analyse = analyser(
        evenement, incident, catalogue, resultat_=resultat(), route=Route.LLM, criticite=criticite
    )

    assert analyse is None


def test_action_interdite_pour_le_type_retiree(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    """Deuxième protection : l'action est refusée, le diagnostic est gardé, la raison notée."""
    analyse = analyser(
        evenement,
        incident,
        catalogue,
        resultat_=resultat(action="get_container_logs"),
        route=Route.REGLE,
    )

    assert analyse is not None
    assert analyse.recommended_action is None
    assert analyse.probable_cause == "Un job du pipeline a échoué."
    assert analyse.evidence[1] == (
        "action get_container_logs non proposée : action pas prévue pour ce type d'incident"
    )


def test_composant_inconnu_pas_d_action(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    inconnu = evenement.model_copy(update={"component": "UNKNOWN"})
    incident.composants = {"UNKNOWN"}

    analyse = analyser(inconnu, incident, catalogue, resultat_=resultat(), route=Route.REGLE)

    assert analyse is not None
    assert analyse.recommended_action is None
    assert analyse.evidence[1] == (
        "action get_job_logs non proposée : cible absente du catalogue des composants"
    )


def test_preliminaire_sans_action_soumise_a_approbation(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    """La demande d'approbation part avec l'analyse finale, jamais avec la préliminaire."""
    analyse = analyser(
        evenement,
        incident,
        catalogue,
        resultat_=resultat(action="retrigger_pipeline", confiance=0.6),
        route=Route.LLM,
        criticite=Criticality.HIGH,
    )

    assert analyse is not None
    assert analyse.recommended_action is None
    assert "approbation demandée avec l'analyse finale" in analyse.evidence[1]


def test_complete_garde_l_action_soumise_a_approbation(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    analyse = analyser(
        evenement,
        incident,
        catalogue,
        resultat_=resultat(action="retrigger_pipeline"),
        route=Route.REGLE,
    )

    assert analyse is not None
    assert analyse.recommended_action is not None
    assert analyse.recommended_action.requires_approval is True


def test_au_plus_10_composants(evenement: Event, incident: Incident, catalogue: Catalogue) -> None:
    incident.composants = {f"composant-{i:02d}" for i in range(12)}

    analyse = analyser(evenement, incident, catalogue, resultat_=resultat(), route=Route.REGLE)

    assert analyse is not None
    assert len(analyse.components) == 10


def test_trace_id_vide_remplace_par_l_id_de_l_evenement(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    """Le contrat Event accepte un trace_id vide, le contrat Analyse non."""
    sans_trace = evenement.model_copy(update={"trace_id": ""})

    analyse = analyser(sans_trace, incident, catalogue, resultat_=resultat(), route=Route.REGLE)

    assert analyse is not None
    assert analyse.trace_id == str(evenement.id)


def test_champs_lisibles_et_distincts(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    """Titre, résumé, cause et justification disent chacun une chose différente."""
    analyse = analyser(evenement, incident, catalogue, resultat_=resultat(), route=Route.REGLE)

    assert analyse is not None
    assert analyse.title == "Échec de pipeline sur backend (PRODUCTION)"
    assert analyse.summary == "3 événements depuis le 2026-11-20 10:15 UTC, criticité MEDIUM."
    assert analyse.probable_cause == "Un job du pipeline a échoué."
    assert analyse.recommended_action is not None
    assert analyse.recommended_action.justification == "Les logs du job montrent l'erreur."


def test_preliminaire_annonce_la_suite(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    analyse = analyser(
        evenement,
        incident,
        catalogue,
        resultat_=resultat(confiance=0.6),
        route=Route.LLM,
        criticite=Criticality.HIGH,
    )

    assert analyse is not None
    assert analyse.summary.endswith(SUITE_LLM)
    assert SANS_REGLE not in analyse.summary


def test_une_analyse_par_regle_ne_consulte_pas_la_documentation(
    evenement: Event, incident: Incident, catalogue: Catalogue
) -> None:
    analyse = analyser(evenement, incident, catalogue, resultat_=resultat(), route=Route.REGLE)

    assert analyse is not None
    assert analyse.rag_status is RagStatus.NOT_CONSULTED
    assert analyse.schema_version == "1.1"
