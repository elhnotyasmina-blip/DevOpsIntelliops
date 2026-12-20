"""Tests de la vérification de la réponse du LLM (aucun appel au modèle)."""

from typing import Any

import pytest

from app.actions.models import CatalogueActions
from app.agents.analysis.llm.schema import DiagnosticLLM
from app.agents.analysis.llm.verification import DiagnosticVerifie, verifier_diagnostic
from app.catalogue.models import IncidentType

SOURCE = (
    "<incident>\nmessage : job 'tests' failed: connection refused localhost:5432\n</incident>\n"
    "<logs>\n  variables:\n    DATABASE_URL: postgresql://app@localhost:5432/test\n</logs>"
)
CAUSE = "DATABASE_URL pointe vers localhost au lieu de l'alias postgres."


def diagnostic(**valeurs: Any) -> DiagnosticLLM:
    base: dict[str, Any] = {
        "cause_probable": CAUSE,
        "preuves": ["connection refused localhost:5432"],
        "sources": [],
        "action_recommandee": "aucune",
        "justification_action": None,
        "action_hors_catalogue": None,
    }
    return DiagnosticLLM.model_validate(base | valeurs)


@pytest.fixture
def verifier(catalogue_actions: CatalogueActions) -> Any:
    def _verifier(
        reponse: DiagnosticLLM, type_incident: IncidentType = IncidentType.PIPELINE
    ) -> DiagnosticVerifie:
        return verifier_diagnostic(
            reponse, SOURCE, catalogue_actions, frozenset({"backend"}), "backend", type_incident
        )

    return _verifier


def test_reponse_correcte_gardee_telle_quelle(verifier: Any) -> None:
    resultat = verifier(diagnostic())

    assert resultat.cause == CAUSE
    assert resultat.preuves == ("connection refused localhost:5432",)
    assert resultat.action is None
    assert resultat.anomalies == ()
    assert resultat.confiance == 0.65


def test_une_preuve_inventee_est_retiree_et_baisse_la_confiance(verifier: Any) -> None:
    resultat = verifier(
        diagnostic(
            preuves=["connection refused localhost:5432", "le service postgres est en panne"]
        )
    )

    assert resultat.preuves == ("connection refused localhost:5432",)
    assert resultat.anomalies == ("preuve_absente",)
    assert resultat.confiance == 0.45


def test_une_preuve_recopiee_sur_plusieurs_lignes_est_reconnue(verifier: Any) -> None:
    resultat = verifier(
        diagnostic(preuves=["variables:\nDATABASE_URL: postgresql://app@localhost:5432/test"])
    )

    assert resultat.anomalies == ()
    assert resultat.preuves == ("variables: DATABASE_URL: postgresql://app@localhost:5432/test",)


def test_une_preuve_trop_courte_ne_compte_pas(verifier: Any) -> None:
    resultat = verifier(diagnostic(preuves=["failed"]))

    assert resultat.preuves == ()
    assert resultat.anomalies == ("preuve_absente",)


def test_au_plus_trois_preuves(verifier: Any) -> None:
    extraits = [
        "job 'tests' failed",
        "connection refused localhost:5432",
        "DATABASE_URL: postgresql://app@localhost:5432/test",
        "postgresql://app@localhost:5432/test",
    ]
    resultat = verifier(diagnostic(preuves=extraits))

    assert len(resultat.preuves) == 3


def test_une_action_permise_est_completee_par_le_catalogue(verifier: Any) -> None:
    resultat = verifier(
        diagnostic(
            action_recommandee="retrigger_pipeline",
            justification_action="Relancer après correction de la variable.",
        )
    )

    assert resultat.action is not None
    assert resultat.action.action_id == "retrigger_pipeline"
    assert resultat.action.requires_approval is True
    assert resultat.action.target == "backend"


def test_une_action_d_un_autre_type_est_refusee(verifier: Any) -> None:
    resultat = verifier(
        diagnostic(action_recommandee="get_image_info", justification_action="Voir l'image.")
    )

    assert resultat.action is None
    assert resultat.anomalies == ("action_refusee",)
    assert resultat.confiance == 0.45


def test_une_action_sans_justification_est_refusee(verifier: Any) -> None:
    resultat = verifier(diagnostic(action_recommandee="retrigger_pipeline"))

    assert resultat.action is None
    assert resultat.anomalies == ("action_refusee",)


def test_sans_cause_la_confiance_est_nulle(verifier: Any) -> None:
    resultat = verifier(diagnostic(cause_probable=None))

    assert resultat.cause is None
    assert resultat.confiance == 0.0


def test_la_lacune_est_gardee_comme_texte_court(verifier: Any) -> None:
    resultat = verifier(diagnostic(action_hors_catalogue="Corriger DATABASE_URL. " * 20))

    assert resultat.lacune is not None
    assert len(resultat.lacune) <= 200


def verifier_sources(
    catalogue: CatalogueActions, citees: list[str], fournies: set[str]
) -> DiagnosticVerifie:
    return verifier_diagnostic(
        diagnostic(sources=citees),
        SOURCE,
        catalogue,
        frozenset({"backend"}),
        "backend",
        IncidentType.PIPELINE,
        frozenset(fournies),
    )


def test_les_sources_fournies_sont_gardees_sans_doublon(
    catalogue_actions: CatalogueActions,
) -> None:
    resultat = verifier_sources(catalogue_actions, ["D2", "D1", "D2"], {"D1", "D2"})

    assert resultat.sources == ("D2", "D1")
    assert resultat.anomalies == ()


def test_une_source_inventee_est_retiree(catalogue_actions: CatalogueActions) -> None:
    resultat = verifier_sources(catalogue_actions, ["D1", "D7", "D9"], {"D1"})

    assert resultat.sources == ("D1",)
    assert resultat.anomalies == ("source_inconnue",)


def test_sans_passage_fourni_aucune_source(catalogue_actions: CatalogueActions) -> None:
    resultat = verifier_sources(catalogue_actions, ["D1"], set())

    assert resultat.sources == ()
    assert resultat.anomalies == ("source_inconnue",)


def test_une_citation_ne_change_pas_la_confiance(catalogue_actions: CatalogueActions) -> None:
    """Une citation dit « je m'appuie sur ce cas général », elle ne prouve rien sur l'incident."""
    sans = verifier_sources(catalogue_actions, [], {"D1"})
    avec = verifier_sources(catalogue_actions, ["D1"], {"D1"})

    assert avec.confiance == sans.confiance
