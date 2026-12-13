"""Empreinte : le même problème donne la même empreinte, un autre problème une autre."""

import pytest

from app.agents.analysis.empreinte import calculer_empreinte, gabarit
from app.contracts.event import Environment, Event


@pytest.mark.parametrize(
    ("message", "attendu"),
    [
        ("Connection to 10.0.4.12:5432 refused", "Connection to <IP> refused"),
        ("request 3f6c2b1e-8d4a-4c3b-9f1e-2a7d5c9b0e14 failed", "request <UUID> failed"),
        ("started at 2026-11-20T10:15:00Z", "started at <DATE>"),
        ("commit 8f3a21 broke the build", "commit <ID> broke the build"),
        ("after 3 retries in 30s", "after <NUM> retries in <NUM>s"),
        ("too   many\n spaces ", "too many spaces"),
    ],
)
def test_valeurs_variables_remplacees(message: str, attendu: str) -> None:
    assert gabarit(message) == attendu


@pytest.mark.parametrize(
    "message",
    [
        "Job unit-tests failed with exit code 137",
        "Upstream returned HTTP 503",
        "Found CVE-2024-3094 in xz-utils",
    ],
)
def test_valeurs_significatives_gardees(message: str) -> None:
    assert gabarit(message) == message


def test_exemple_du_rapport_meme_gabarit() -> None:
    premier = "Connection to 10.0.4.12:5432 refused after 3 retries (request 8f3a21)"
    second = "Connection to 10.0.4.19:5432 refused after 5 retries (request 77b0c4)"

    assert gabarit(premier) == gabarit(second)


def test_meme_probleme_meme_empreinte(evenement: Event) -> None:
    premier = evenement.model_copy(update={"message": "Job 48213 failed with exit code 1 in 42s"})
    second = evenement.model_copy(update={"message": "Job 48214 failed with exit code 1 in 57s"})

    assert calculer_empreinte(premier) == calculer_empreinte(second)


def test_exit_code_different_autre_empreinte(evenement: Event) -> None:
    autre_code = evenement.model_copy(
        update={"message": "Job unit-tests failed with exit code 137"}
    )

    assert calculer_empreinte(evenement) != calculer_empreinte(autre_code)


def test_autre_environnement_autre_empreinte(evenement: Event) -> None:
    en_test = evenement.model_copy(update={"environment": Environment.TEST})

    assert calculer_empreinte(evenement) != calculer_empreinte(en_test)


def test_empreinte_sha256_en_hexadecimal(evenement: Event) -> None:
    empreinte = calculer_empreinte(evenement)

    assert len(empreinte) == 64
    assert set(empreinte) <= set("0123456789abcdef")
