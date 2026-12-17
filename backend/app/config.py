"""Application configuration loaded from environment variables (or a .env file)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "IAM Access Management Agent"
    database_url: str = "postgresql+psycopg://iam:iam@localhost:5432/iam"

    # Auth (JWT bearer tokens issued via the OAuth 2.0 password flow)
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    bcrypt_rounds: int = 12

    # AI agent. If no key is configured the deterministic rule-based agent is used.
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    agent_max_steps: int = 8

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]
    seed_demo_data: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
