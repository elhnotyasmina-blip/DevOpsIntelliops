"""Configuration centralisee (variables d'environnement)."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    log_level: str = "INFO"

    # Limitation de taille des requêtes d'ingestion
    ingestion_max_body_bytes: int = Field(
        default=2 * 1024 * 1024,
        gt=0,
    )

    database_url: str = "postgresql://intelliops:change_me@postgres:5432/intelliops"
    llm_provider: str = "ollama"
    llm_model: str = "llama3.1:8b"
    llm_base_url: str = "http://ollama:11434"
    llm_confidence_threshold: float = 0.7
    qdrant_url: str = "http://qdrant:6333"
    qdrant_api_key: str = ""
    rag_collection: str = "intelliops_knowledge"
    rag_knowledge_dir: str = "/app/knowledge"
    rag_top_k: int = 4

    # Un fichier par source (secrets/README.md), dossier monte en lecture seule
    webhook_secrets_dir: str = "/run/secrets/webhooks"


settings = Settings()
