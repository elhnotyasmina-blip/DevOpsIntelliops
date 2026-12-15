"""Tests du choix du modèle de langage (aucun appel réseau)."""

from typing import Any

import pytest
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI

from app.agents.analysis.llm.fournisseurs import ConfigurationLLMInvalide, creer_modele
from app.config import Settings

FAUSSE_CLE = "gsk_FAUX_SECRET_DE_TEST_123"  # noqa: S105


@pytest.fixture(autouse=True)
def sans_variables_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Les tests ne doivent jamais lire la vraie configuration du terminal."""
    for nom in ("LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY", "LLM_ALLOW_EXTERNAL"):
        monkeypatch.delenv(nom, raising=False)


def config(**valeurs: Any) -> Settings:
    """Une configuration de test, sans lire de fichier .env."""
    return Settings(_env_file=None, **valeurs)  # type: ignore[call-arg]


def config_externe(**valeurs: Any) -> Settings:
    base: dict[str, Any] = {
        "llm_provider": "openai",
        "llm_base_url": "https://api.groq.com/openai/v1",
        "llm_model": "openai/gpt-oss-120b",
        "llm_api_key": FAUSSE_CLE,
        "llm_allow_external": True,
    }
    return config(**(base | valeurs))


def test_par_defaut_ollama_et_api_externe_interdite() -> None:
    defaut = config()

    assert defaut.llm_provider == "ollama"
    assert defaut.llm_allow_external is False


def test_ollama_cree_un_modele_ollama_sans_raisonnement() -> None:
    modele = creer_modele(config(llm_provider="ollama", llm_model="llama3.2:3b"))

    assert isinstance(modele, ChatOllama)
    assert modele.model == "llama3.2:3b"
    assert modele.reasoning is False
    assert modele.temperature == 0.0


def test_api_externe_autorisee_cree_un_modele_compatible_openai() -> None:
    modele = creer_modele(config_externe())

    assert isinstance(modele, ChatOpenAI)
    assert modele.model_name == "openai/gpt-oss-120b"
    assert modele.openai_api_base == "https://api.groq.com/openai/v1"


def test_la_cle_n_apparait_jamais_dans_l_affichage_du_modele() -> None:
    modele = creer_modele(config_externe())

    assert FAUSSE_CLE not in repr(modele)
    assert FAUSSE_CLE not in str(modele)


def test_api_externe_refusee_si_sortie_des_donnees_interdite() -> None:
    with pytest.raises(ConfigurationLLMInvalide, match="LLM_ALLOW_EXTERNAL"):
        creer_modele(config_externe(llm_allow_external=False))


def test_api_externe_refusee_sans_cle() -> None:
    with pytest.raises(ConfigurationLLMInvalide, match="LLM_API_KEY"):
        creer_modele(config_externe(llm_api_key=None))


def test_fournisseur_inconnu_refuse() -> None:
    with pytest.raises(ConfigurationLLMInvalide, match="inconnu"):
        creer_modele(config(llm_provider="gemini"))
