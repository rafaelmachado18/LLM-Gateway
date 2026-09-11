from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    GEMINI_API_KEY: str
    ANTHROPIC_API_KEY: str | None = None
    GROQ_API_KEY: str | None = None

    DATABASE_URL: str
    REDIS_URL: str

    BOOTSTRAP_DEV_KEY: str = "dev-local"
    BOOTSTRAP_SUPPORT_KEY: str = "support-agent"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
