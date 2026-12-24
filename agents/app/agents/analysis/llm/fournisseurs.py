"""Choix du modèle de langage selon la configuration (Strategy pattern).

LangChain fournit déjà l'interface commune, ``BaseChatModel`` : ``ChatOllama`` et
``ChatOpenAI`` s'utilisent de la même façon. Ce module choisit le bon modèle et
applique les règles de sécurité avant toute sortie de données.
"""

from enum import StrEnum

from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.config import Settings


class FournisseurLLM(StrEnum):
    """Fournisseurs possibles (valeurs de LLM_PROVIDER)."""

    OLLAMA = "ollama"
    OPENAI = "openai"  # toute API compatible OpenAI : Groq, Mistral, OpenAI...


class ConfigurationLLMInvalide(Exception):
    """La configuration ne permet pas de créer le modèle en sécurité."""


def fournisseur_actif(config: Settings) -> FournisseurLLM:
    """Le fournisseur choisi par LLM_PROVIDER, ou refus s'il est inconnu."""
    try:
        return FournisseurLLM(config.llm_provider)
    except ValueError:
        message = f"fournisseur LLM inconnu : {config.llm_provider!r}"
        raise ConfigurationLLMInvalide(message) from None


def _externe(config: Settings) -> tuple[str, str, SecretStr]:
    """Adresse, modèle et clé de l'API externe, ou refus si la sortie n'est pas sûre.

    Docker Compose transmet une variable absente comme une chaîne vide : vide = absent.
    """
    if not config.llm_allow_external:
        raise ConfigurationLLMInvalide("API externe interdite : LLM_ALLOW_EXTERNAL vaut false")
    cle = config.llm_api_key
    if cle is None or not cle.get_secret_value():
        raise ConfigurationLLMInvalide("API externe choisie sans LLM_API_KEY")
    if not config.llm_external_base_url or not config.llm_external_model:
        raise ConfigurationLLMInvalide(
            "API externe choisie sans LLM_EXTERNAL_BASE_URL ou LLM_EXTERNAL_MODEL"
        )
    return config.llm_external_base_url, config.llm_external_model, cle


def nom_modele(config: Settings) -> str:
    """Le modèle du fournisseur actif (pour llm_meta et l'affichage)."""
    if fournisseur_actif(config) is FournisseurLLM.OLLAMA:
        return config.llm_ollama_model
    return _externe(config)[1]


def creer_modele(config: Settings) -> BaseChatModel:
    """Crée le modèle choisi par LLM_PROVIDER, ou refuse si la configuration est dangereuse."""
    if fournisseur_actif(config) is FournisseurLLM.OLLAMA:
        return ChatOllama(
            base_url=config.llm_ollama_base_url,
            model=config.llm_ollama_model,
            temperature=config.llm_temperature,
            reasoning=False,
            client_kwargs={"timeout": config.llm_timeout_s},
        )

    # API externe : les données sortent, donc trois verrous (autorisation, clé, adresse)
    adresse, modele, cle = _externe(config)
    return ChatOpenAI(
        base_url=adresse,
        model=modele,
        api_key=cle,
        temperature=config.llm_temperature,
        timeout=config.llm_timeout_s,
        max_retries=2,
    )
