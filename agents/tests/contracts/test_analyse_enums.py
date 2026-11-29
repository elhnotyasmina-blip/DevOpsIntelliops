"""Contrat Analyse : listes fermées de valeurs."""

import pytest

from app.contracts.analyse import AnalysisStatus, Change, Criticality, Method


def test_criticites_autorisees() -> None:
    assert [c.value for c in Criticality] == ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


def test_criticite_comparee_par_rang_et_non_par_texte() -> None:
    assert "HIGH" < "LOW"  # piège : l'ordre alphabétique est faux
    assert [c.rang for c in Criticality] == [1, 2, 3, 4]
    assert Criticality.HIGH.au_moins(Criticality.LOW)
    assert Criticality.HIGH.au_moins(Criticality.HIGH)
    assert not Criticality.MEDIUM.au_moins(Criticality.HIGH)


def test_statuts_analyse_autorises() -> None:
    assert {s.value for s in AnalysisStatus} == {
        "preliminary",
        "complete",
        "degraded",
        "incomplete",
    }


def test_methodes_identiques_au_backend() -> None:
    assert {m.value for m in Method} == {"rule", "llm"}


def test_changements_autorises() -> None:
    assert {c.value for c in Change} == {"criticality", "action", "approval"}


def test_info_n_est_pas_une_criticite() -> None:
    with pytest.raises(ValueError):
        Criticality("INFO")
