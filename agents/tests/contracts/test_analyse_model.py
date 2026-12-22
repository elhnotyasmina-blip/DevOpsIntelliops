"""Contrat Analyse : structure et cohérence du modèle."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.contracts.analyse import Analyse, AnalysisStatus, Change, Criticality, Method

LLM_META = {"provider": "ollama", "model": "qwen3:4b", "attempts": 1}
ACTION_SENSIBLE = {
    "action_id": "retrigger_pipeline",
    "target": "backend",
    "justification": "Relancer le pipeline après correction du test.",
    "risk": "HIGH",
    "requires_approval": True,
}
DEUX_EVENEMENTS = [
    "3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14",
    "7b2e4d6f-1a3c-4e5b-8d7f-9c0a1b2c3d4e",
]
SOURCE_RAG = {"document": "conteneur_oom", "document_version": 1, "section": "Checks", "score": 0.8}


def test_analyse_preliminaire_valide(analyse_valide: dict[str, Any]) -> None:
    analyse = Analyse.model_validate(analyse_valide)

    assert analyse.analysis_status is AnalysisStatus.PRELIMINARY
    assert analyse.method is Method.RULE
    assert analyse.criticality is Criticality.HIGH
    assert analyse.changes_from_previous is None


def test_analyse_finale_llm_valide(analyse_valide: dict[str, Any]) -> None:
    analyse_valide.update(
        {
            "version": 2,
            "analysis_status": "COMPLETE",
            "method": "LLM",
            "confidence": 0.82,
            "llm_meta": LLM_META,
            "recommended_action": ACTION_SENSIBLE,
            "human_review_required": False,
            "rag_status": "NOT_USED",
            "changes_from_previous": ["ACTION", "APPROVAL"],
        }
    )

    analyse = Analyse.model_validate(analyse_valide)

    assert analyse.changes_from_previous == (Change.ACTION, Change.APPROVAL)


def test_analyse_degradee_garde_la_trace_du_llm(analyse_valide: dict[str, Any]) -> None:
    analyse_valide.update(
        {
            "version": 2,
            "analysis_status": "DEGRADED",
            "human_review_required": True,
            "llm_meta": LLM_META | {"attempts": 2, "failure_cause": "timeout"},
            "changes_from_previous": [],
            "rag_status": "UNAVAILABLE",
        }
    )

    analyse = Analyse.model_validate(analyse_valide)

    assert analyse.llm_meta is not None
    assert analyse.llm_meta.failure_cause == "timeout"


def test_v1_sans_action_valide(analyse_valide: dict[str, Any]) -> None:
    del analyse_valide["recommended_action"]

    assert Analyse.model_validate(analyse_valide).recommended_action is None


def test_composant_inconnu_accepte(analyse_valide: dict[str, Any]) -> None:
    analyse_valide["components"] = ["UNKNOWN"]

    assert Analyse.model_validate(analyse_valide).components == ("UNKNOWN",)


@pytest.mark.parametrize(
    "champ",
    ["incident_id", "version", "title", "criticality", "analysis_status", "method", "summary"],
)
def test_champ_obligatoire_manquant_refuse(analyse_valide: dict[str, Any], champ: str) -> None:
    del analyse_valide[champ]

    with pytest.raises(ValidationError):
        Analyse.model_validate(analyse_valide)


@pytest.mark.parametrize(
    ("champ", "valeur"),
    [
        ("version", 0),
        ("criticality", "INFO"),
        ("analysis_status", "preliminary"),
        ("type", "database"),
        ("event_ids", []),
        ("components", []),
        ("components", ["Backend API"]),
    ],
)
def test_valeur_invalide_refusee(analyse_valide: dict[str, Any], champ: str, valeur: Any) -> None:
    analyse_valide[champ] = valeur

    with pytest.raises(ValidationError):
        Analyse.model_validate(analyse_valide)


def test_champ_inconnu_refuse(analyse_valide: dict[str, Any]) -> None:
    analyse_valide["status"] = "OPEN"

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Analyse.model_validate(analyse_valide)


@pytest.mark.parametrize(
    ("changements", "message"),
    [
        # Méthode et trace du LLM
        ({"method": "LLM", "analysis_status": "COMPLETE"}, "exige confidence et llm_meta"),
        (
            {"version": 2, "analysis_status": "COMPLETE", "llm_meta": LLM_META},
            "llm_meta seulement si",
        ),
        (
            {"version": 2, "analysis_status": "DEGRADED", "changes_from_previous": []},
            "degraded exige llm_meta avec failure_cause",
        ),
        # Statut
        ({"analysis_status": "INCOMPLETE"}, "ne propose aucune action"),
        (
            {
                "version": 2,
                "analysis_status": "DEGRADED",
                "llm_meta": LLM_META | {"failure_cause": "timeout"},
                "changes_from_previous": [],
            },
            "exige une revue humaine",
        ),
        ({"method": "LLM", "confidence": 0.8, "llm_meta": LLM_META}, "faite par règles"),
        ({"recommended_action": ACTION_SENSIBLE}, "aucune action soumise à approbation"),
        ({"version": 2, "changes_from_previous": []}, "preliminary est toujours la v1"),
        # Versions
        ({"changes_from_previous": ["ACTION"]}, "v1 n'a pas de changes_from_previous"),
        ({"version": 2, "analysis_status": "COMPLETE"}, "changes_from_previous est obligatoire"),
        # Événements
        ({"event_ids": DEUX_EVENEMENTS}, "plus d'event_ids que d'événements"),
        # Documentation (RAG)
        ({"rag_status": "USED"}, "USED si et seulement si rag_sources"),
        (
            {"rag_sources": [SOURCE_RAG]},
            "USED si et seulement si rag_sources",
        ),
        ({"rag_status": "NONE_RELEVANT"}, "NOT_CONSULTED si et seulement si aucun LLM"),
    ],
)
def test_analyse_incoherente_refusee(
    analyse_valide: dict[str, Any], changements: dict[str, Any], message: str
) -> None:
    analyse_valide.update(changements)

    with pytest.raises(ValidationError, match=message):
        Analyse.model_validate(analyse_valide)
