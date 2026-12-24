"""Configuration centralisee (variables d'environnement)."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    log_level: str = "INFO"
    database_url: str = "postgresql://intelliops:change_me@postgres:5432/intelliops"
    # LLM : les deux fournisseurs sont décrits ; LLM_PROVIDER choisit l'actif au démarrage
    llm_provider: str = "ollama"
    llm_ollama_base_url: str = "http://ollama:11434"
    llm_ollama_model: str = "llama3.1:8b"
    llm_external_base_url: str | None = None  # API compatible OpenAI (Groq, Mistral...)
    llm_external_model: str | None = None
    llm_api_key: SecretStr | None = None  # clé de l'API externe
    llm_allow_external: bool = False  # verrou : true pour accepter que les données sortent
    llm_temperature: float = Field(default=0.0, ge=0, le=2)
    llm_timeout_s: float = Field(default=60.0, gt=0)
    llm_max_tours: int = Field(default=5, ge=1, le=5)
    llm_confidence_threshold: float = 0.7
    qdrant_url: str = "http://qdrant:6333"
    qdrant_api_key: SecretStr | None = None  # vide = pas de clé (dev)
    rag_collection: str = "intelliops_knowledge"
    rag_knowledge_dir: str = "/app/knowledge"
    rag_active: bool = True  # false : analyse sans RAG (mesure avec / sans, exploitation)
    rag_outil_actif: bool = True  # false : pas d'outil de recherche pour le LLM (mesure)
    rag_top_k: int = Field(default=4, ge=1, le=20)
    rag_seuil_cosinus: float = Field(default=0.5, ge=0, le=1)  # provisoire : calibré tâche 4
    # Modèle d'embedding : doit être celui préchargé dans l'image (ARG du Dockerfile)
    rag_embedding_model: str = "Qwen/Qwen3-Embedding-0.6B-Q"
    # Un fichier par source (secrets/README.md), dossier monte en lecture seule
    webhook_secrets_dir: str = "/run/secrets/webhooks"


settings = Settings()
