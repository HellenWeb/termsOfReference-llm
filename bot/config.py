from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    bot_token: SecretStr
    llm_api_key: SecretStr
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    log_level: str = "INFO"
    environment: str = "development"
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    redis_url: str = "redis://localhost:6379/0"
    generation_cost_credits: int = 1
    free_welcome_credits: int = 1
    telegram_payment_provider_token: SecretStr | None = None
    worker_max_jobs: int = 10
    worker_job_timeout_seconds: int = 900
    # Объектное хранилище (S3-совместимое). Если s3_bucket не задан — сохраняем локально.
    s3_endpoint_url: str | None = None
    s3_bucket: str | None = None
    s3_access_key: SecretStr | None = None
    s3_secret_key: SecretStr | None = None
    s3_region: str = "us-east-1"
    s3_public_url: str | None = None
    local_storage_dir: str = "./data/artifacts"
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


def get_settings() -> Settings:
    return Settings()
