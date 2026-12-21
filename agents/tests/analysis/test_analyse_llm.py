"""Tests de l'analyse construite à partir du résultat du LLM (aucun appel au modèle)."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.agents.analysis.analyse_llm import construire_analyse_llm
from app.agents.analysis.correlation import Incident
from app.agents.analysis.llm.service import ECHEC_FOURNISSEUR, ResultatLLM
from app.agents.analysis.llm.verification import DiagnosticVerifie
from app.agents.analysis.rag.recherche import Passage, ResultatRecherche, StatutRecherche
from app.catalogue.models import IncidentType
from app.contracts.analyse import (
    Analyse,
    AnalysisStatus,
    Change,
    Criticality,
    Method,
    RagSource,
    RagStatus,
    RecommendedAction,
)
from app.contracts.event import Environment, Event

MAINTENANT = datetime(2026, 12, 2, 9, 30, tzinfo=UTC)
CAUSE = "DATABASE_URL pointe vers localhost au lieu de postgres."
RELANCE = RecommendedAction(
    action_id="retrigger_pipeline",
    target="backend",
    justification="Relancer après correction.",
    risk=Criticality.HIGH,
    requires_approval=True,
)


@pytest.fixture
def incident(evenement: Event) -> Incident:
    instant = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
    return Incident(
        id=uuid4(),
        environment=Environment.PRODUCTION,
        composants={"backend"},
        occurrences={"empreinte": 1},
        first_seen=instant,
        last_seen=instant,
        event_ids=[evenement.id],
    )


def verifie(**valeurs: Any) -> DiagnosticVerifie:
    base: dict[str, Any] = {
        "cause": CAUSE,
        "preuves": ("connection refused localhost:5432",),
        "action": None,
        "lacune": None,
        "confiance": 0.8,
        "anomalies": (),
    }
    return DiagnosticVerifie(**(base | valeurs))


def reussi(diagnostic: DiagnosticVerifie, limite: bool = False) -> ResultatLLM:
    return ResultatLLM(diagnostic, 1, None, 1, limite)


def construire(
    evenement: Event, incident: Incident, resultat: ResultatLLM, precedente: Analyse | None = None
) -> Analyse:
    return construire_analyse_llm(
        evenement=evenement,
        incident=incident,
        criticite=Criticality.HIGH,
        raisons=(),
        type_incident=IncidentType.PIPELINE,
        resultat=resultat,
        precedente=precedente,
        fournisseur="openai",
        modele="openai/gpt-oss-120b",
        seuil=0.7,
        config_version=1,
        maintenant=MAINTENANT,
    )


@pytest.fixture
def preliminaire(evenement: Event, incident: Incident) -> Analyse:
    """Une v1 préliminaire par la règle, comme pour un incident grave en attente du LLM."""
    analyse = construire(evenement, incident, reussi(verifie()))
    return analyse.model_copy(
        update={
            "analysis_status": AnalysisStatus.PRELIMINARY,
            "method": Method.RULE,
            "probable_cause": "Cause proposée par la règle.",
            "confidence": 0.6,
            "evidence": ("Règle C-002 (v1)",),
            "llm_meta": None,
        }
    )


def test_complete_et_sure_sans_revue(evenement: Event, incident: Incident) -> None:
    analyse = construire(evenement, incident, reussi(verifie()))

    assert analyse.analysis_status is AnalysisStatus.COMPLETE
    assert analyse.method is Method.LLM
    assert analyse.version == 1
    assert analyse.probable_cause == CAUSE
    assert analyse.confidence == 0.8
    assert analyse.human_review_required is False
    assert analyse.llm_meta is not None
    assert (analyse.llm_meta.provider, analyse.llm_meta.attempts) == ("openai", 1)
    assert analyse.changes_from_previous is None


def test_confiance_sous_le_seuil_demande_une_revue(evenement: Event, incident: Incident) -> None:
    analyse = construire(evenement, incident, reussi(verifie(confiance=0.5)))

    assert analyse.human_review_required is True


def test_action_soumise_a_approbation_demande_une_revue(
    evenement: Event, incident: Incident
) -> None:
    analyse = construire(evenement, incident, reussi(verifie(action=RELANCE)))

    assert analyse.recommended_action == RELANCE
    assert analyse.human_review_required is True


def test_sans_cause_incomplete_et_aucune_action(evenement: Event, incident: Incident) -> None:
    analyse = construire(
        evenement, incident, reussi(verifie(cause=None, confiance=0.0, action=RELANCE))
    )

    assert analyse.analysis_status is AnalysisStatus.INCOMPLETE
    assert analyse.recommended_action is None
    assert analyse.human_review_required is True
    assert analyse.confidence == 0.0


def test_limite_de_tours_atteinte_incomplete(evenement: Event, incident: Incident) -> None:
    analyse = construire(evenement, incident, reussi(verifie(), limite=True))

    assert analyse.analysis_status is AnalysisStatus.INCOMPLETE


def test_analyse_incomplete_garde_une_confiance_basse(evenement: Event, incident: Incident) -> None:
    analyse = construire(evenement, incident, reussi(verifie(confiance=0.95), limite=True))

    assert analyse.analysis_status is AnalysisStatus.INCOMPLETE
    assert analyse.confidence == 0.5  # plafonnée, au lieu de 0.95


def test_analyse_incomplete_ne_remonte_pas_une_confiance_deja_basse(
    evenement: Event, incident: Incident
) -> None:
    analyse = construire(evenement, incident, reussi(verifie(confiance=0.3), limite=True))

    assert analyse.confidence == 0.3


def test_echec_du_llm_sans_version_precedente(evenement: Event, incident: Incident) -> None:
    echec = ResultatLLM(None, 1, ECHEC_FOURNISSEUR, 0, False)

    analyse = construire(evenement, incident, echec)

    assert analyse.analysis_status is AnalysisStatus.DEGRADED
    assert analyse.method is Method.RULE
    assert analyse.probable_cause is None
    assert analyse.llm_meta is not None
    assert analyse.llm_meta.failure_cause == ECHEC_FOURNISSEUR
    assert analyse.human_review_required is True


def test_echec_du_llm_repli_sur_la_regle_de_la_v1(
    evenement: Event, incident: Incident, preliminaire: Analyse
) -> None:
    echec = ResultatLLM(None, 2, "json_invalide", 1, False)

    analyse = construire(evenement, incident, echec, precedente=preliminaire)

    assert analyse.version == 2
    assert analyse.analysis_status is AnalysisStatus.DEGRADED
    assert analyse.probable_cause == "Cause proposée par la règle."
    assert analyse.changes_from_previous == ()


def test_apres_une_preliminaire_la_v2_liste_ses_changements(
    evenement: Event, incident: Incident, preliminaire: Analyse
) -> None:
    analyse = construire(evenement, incident, reussi(verifie(action=RELANCE)), preliminaire)

    assert analyse.version == 2
    assert analyse.method is Method.LLM
    assert analyse.changes_from_previous == (Change.ACTION, Change.APPROVAL)


def test_le_resume_annonce_l_issue(evenement: Event, incident: Incident) -> None:
    analyse = construire(evenement, incident, reussi(replace(verifie(), cause=None)))

    assert analyse.summary.endswith("vérification humaine nécessaire.")


def test_la_suggestion_hors_catalogue_est_affichee_sans_devenir_une_action(
    evenement: Event, incident: Incident
) -> None:
    suggestion = "Corriger DATABASE_URL pour utiliser l'hôte postgres."

    analyse = construire(evenement, incident, reussi(verifie(lacune=suggestion)))

    assert analyse.unverified_suggestion == suggestion
    assert analyse.recommended_action is None


def test_sans_diagnostic_pas_de_suggestion(evenement: Event, incident: Incident) -> None:
    analyse = construire(evenement, incident, ResultatLLM(None, 1, ECHEC_FOURNISSEUR, 0, False))

    assert analyse.unverified_suggestion is None


# ---------------------------------------------------------------- sources du RAG

RECHERCHE = ResultatRecherche(
    StatutRecherche.PASSAGES_TROUVES,
    (
        Passage("conteneur_oom", 1, "Causes and triggers", "texte", score=0.823456),
        Passage("conteneur_oom", 1, "Remediations", "texte", score=0.74),
    ),
)


def test_rag_sources_seulement_les_passages_cites(evenement: Event, incident: Incident) -> None:
    resultat = replace(reussi(verifie(sources=("D2",))), passages_fournis=RECHERCHE.passages)

    analyse = construire(evenement, incident, resultat)

    assert analyse.rag_sources == (
        RagSource(document="conteneur_oom v1 · Remediations", score=0.74),
    )


def test_rag_sources_dans_l_ordre_des_citations_avec_le_cosinus(
    evenement: Event, incident: Incident
) -> None:
    resultat = replace(reussi(verifie(sources=("D2", "D1"))), passages_fournis=RECHERCHE.passages)

    analyse = construire(evenement, incident, resultat)

    assert [s.document for s in analyse.rag_sources] == [
        "conteneur_oom v1 · Remediations",
        "conteneur_oom v1 · Causes and triggers",
    ]
    assert analyse.rag_sources[1].score == 0.8235


def test_aucune_citation_aucune_source(evenement: Event, incident: Incident) -> None:
    resultat = replace(reussi(verifie()), passages_fournis=RECHERCHE.passages)

    assert construire(evenement, incident, resultat).rag_sources == ()


def test_echec_du_llm_aucune_source(evenement: Event, incident: Incident) -> None:
    """Repli sur les règles : rien de l'analyse du LLM n'est gardé, ses citations non plus."""
    echec = ResultatLLM(None, 1, ECHEC_FOURNISSEUR, 0, False, RECHERCHE)

    assert construire(evenement, incident, echec).rag_sources == ()


# ---------------------------------------------------------------- statut de la documentation

LACUNE = ResultatRecherche(StatutRecherche.AUCUN_PASSAGE_PERTINENT)
PANNE = ResultatRecherche(StatutRecherche.DOCUMENTATION_INDISPONIBLE)


@pytest.mark.parametrize(
    ("resultat", "attendu"),
    [
        # cité : la documentation a servi
        (
            replace(
                reussi(verifie(sources=("D1",))),
                recherche=RECHERCHE,
                passages_fournis=RECHERCHE.passages,
            ),
            RagStatus.USED,
        ),
        # trouvée, pas citée
        (
            replace(reussi(verifie()), recherche=RECHERCHE, passages_fournis=RECHERCHE.passages),
            RagStatus.NOT_USED,
        ),
        # trouvée, mais le LLM a échoué : rien de son analyse n'est gardé
        (
            ResultatLLM(None, 1, ECHEC_FOURNISSEUR, 0, False, RECHERCHE, RECHERCHE.passages),
            RagStatus.NOT_USED,
        ),
        # rien de pertinent, ni par la recherche automatique ni par l'outil : lacune
        (replace(reussi(verifie()), recherche=LACUNE), RagStatus.NONE_RELEVANT),
        # rien au départ, mais l'outil a trouvé un passage, que le LLM cite
        (
            replace(
                reussi(verifie(sources=("D1",))),
                recherche=LACUNE,
                passages_fournis=RECHERCHE.passages[:1],
            ),
            RagStatus.USED,
        ),
        # RAG en panne : signalé à l'équipe
        (replace(reussi(verifie()), recherche=PANNE), RagStatus.UNAVAILABLE),
        # RAG désactivé par la configuration : aucune recherche, ce n'est pas une panne
        (reussi(verifie()), RagStatus.DISABLED),
    ],
)
def test_statut_de_la_documentation(
    evenement: Event, incident: Incident, resultat: ResultatLLM, attendu: RagStatus
) -> None:
    analyse = construire(evenement, incident, resultat)

    assert analyse.rag_status is attendu
    assert analyse.schema_version == "1.1"
