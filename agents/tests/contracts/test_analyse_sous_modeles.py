"""Contrat Analyse : les sous-modèles, testés un par un."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.contracts.analyse import CriticalityReason, LlmMeta, RagSource, RecommendedAction, Stats


def action(**changements: Any) -> dict[str, Any]:
    """Une action valide (lecture seule), modifiée par les changements demandés."""
    donnees: dict[str, Any] = {
        "action_id": "get_job_logs",
        "target": "backend",
        "justification": "Lire les logs du job pour trouver le test en échec.",
        "risk": "LOW",
        "requires_approval": False,
    }
    return donnees | changements


def test_stats_premier_apres_dernier_refuse() -> None:
    with pytest.raises(ValidationError, match="last_seen doit être après first_seen"):
        Stats.model_validate(
            {
                "events_count": 2,
                "first_seen": "2026-11-20T10:20:00Z",
                "last_seen": "2026-11-20T10:15:00Z",
            }
        )


def test_stats_date_sans_fuseau_refusee() -> None:
    with pytest.raises(ValidationError):
        Stats.model_validate(
            {
                "events_count": 1,
                "first_seen": "2026-11-20T10:15:00",
                "last_seen": "2026-11-20T10:15:00Z",
            }
        )


@pytest.mark.parametrize("facteur", ["composant critique", "Critical_Component", "1_factor", ""])
def test_facteur_doit_etre_un_code(facteur: str) -> None:
    with pytest.raises(ValidationError):
        CriticalityReason.model_validate({"factor": facteur, "effect": 1})


@pytest.mark.parametrize("effet", [-4, 4])
def test_effet_borne(effet: int) -> None:
    with pytest.raises(ValidationError):
        CriticalityReason.model_validate({"factor": "critical_component", "effect": effet})


def test_action_lecture_seule_valide() -> None:
    assert RecommendedAction.model_validate(action()).requires_approval is False


@pytest.mark.parametrize(
    "changements",
    [
        {"action_id": "rm -rf /"},
        {"action_id": "Retrigger_Pipeline"},
        {"target": "Backend API"},
        {"target": "UNKNOWN"},
        {"risk": "INFO"},
    ],
)
def test_action_mal_formee_refusee(changements: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        RecommendedAction.model_validate(action(**changements))


@pytest.mark.parametrize("risque", ["HIGH", "CRITICAL"])
def test_action_risquee_exige_approbation(risque: str) -> None:
    with pytest.raises(ValidationError, match="exige une approbation humaine"):
        RecommendedAction.model_validate(action(risk=risque, requires_approval=False))


def test_action_risquee_avec_approbation_valide() -> None:
    donnees = action(action_id="retrigger_pipeline", risk="HIGH", requires_approval=True)
    assert RecommendedAction.model_validate(donnees).requires_approval is True


SOURCE_RAG = {
    "document": "conteneur_oom",
    "document_version": 2,
    "section": "Checks",
    "score": 0.64,
}


def test_source_rag_valide() -> None:
    source = RagSource.model_validate(SOURCE_RAG)
    assert (source.document, source.document_version, source.section) == (
        "conteneur_oom",
        2,
        "Checks",
    )


@pytest.mark.parametrize(
    "champ, valeur",
    [
        ("score", -0.1),
        ("score", 1.1),
        ("document", "runbooks/pipeline.md"),  # un identifiant de fiche, pas un chemin
        ("document", "conteneur_oom v2 · Checks"),  # plus de libellé collé
        ("document_version", 0),
        ("section", " "),
    ],
)
def test_source_rag_invalide(champ: str, valeur: object) -> None:
    with pytest.raises(ValidationError):
        RagSource.model_validate(SOURCE_RAG | {champ: valeur})


def test_llm_au_moins_une_tentative() -> None:
    with pytest.raises(ValidationError):
        LlmMeta.model_validate({"provider": "ollama", "model": "qwen3:4b", "attempts": 0})


@pytest.mark.parametrize("cause", ["Timeout après 30 s", "ValidationError: token=abc", ""])
def test_cause_echec_doit_etre_un_code(cause: str) -> None:
    with pytest.raises(ValidationError):
        LlmMeta.model_validate(
            {"provider": "ollama", "model": "qwen3:4b", "attempts": 2, "failure_cause": cause}
        )


def test_cause_echec_code_valide() -> None:
    meta = LlmMeta.model_validate(
        {"provider": "ollama", "model": "qwen3:4b", "attempts": 2, "failure_cause": "timeout"}
    )
    assert meta.failure_cause == "timeout"
