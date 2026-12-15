"""Choix du modèle de langage selon la configuration (Strategy pattern).

LangChain fournit déjà l'interface commune, ``BaseChatModel`` : ``ChatOllama`` et
``ChatOpenAI`` s'utilisent de la même façon. Ce module choisit le bon modèle et
applique les règles de sécurité avant toute sortie de données.
"""

from enum import StrEnum

from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI

from app.config import Settings


class FournisseurLLM(StrEnum):
    """Fournisseurs possibles (valeurs de LLM_PROVIDER)."""

    OLLAMA = "ollama"
    OPENAI = "openai"  # toute API compatible OpenAI : Groq, Mistral, OpenAI...


class ConfigurationLLMInvalide(Exception):
    """La configuration ne permet pas de créer le modèle en sécurité."""


def creer_modele(config: Settings) -> BaseChatModel:
    """Crée le modèle choisi par LLM_PROVIDER, ou refuse si la configuration est dangereuse."""
    try:
        fournisseur = FournisseurLLM(config.llm_provider)
    except ValueError:
        message = f"fournisseur LLM inconnu : {config.llm_provider!r}"
        raise ConfigurationLLMInvalide(message) from None

    if fournisseur is FournisseurLLM.OLLAMA:
        return ChatOllama(
            base_url=config.llm_base_url,
            model=config.llm_model,
            temperature=config.llm_temperature,
            reasoning=False,
            client_kwargs={"timeout": config.llm_timeout_s},
        )

    # API externe : les données sortent, donc deux verrous
    if not config.llm_allow_external:
        raise ConfigurationLLMInvalide("API externe interdite : LLM_ALLOW_EXTERNAL vaut false")
    if config.llm_api_key is None:
        raise ConfigurationLLMInvalide("API externe choisie sans LLM_API_KEY")
    return ChatOpenAI(
        base_url=config.llm_base_url,
        model=config.llm_model,
        api_key=config.llm_api_key,
        temperature=config.llm_temperature,
        timeout=config.llm_timeout_s,
        max_retries=2,
    )
