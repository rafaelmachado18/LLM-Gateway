from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    GOOGLE_API_KEY: str
    DATABASE_URL: str = "postgresql://rafael:123@localhost:5433/agent_memory"
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "kb_suporte"
    SCORE_THRESHOLD: float = 0.5
    RETRIEVE_LIMIT: int = 3
    MAX_PDF_MB: int = 20

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
