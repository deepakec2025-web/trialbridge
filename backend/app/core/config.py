from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("DATABASE_URL must be a non-empty database URL.")
    normalized = value.strip()
    if normalized.startswith("postgres://"):
        normalized = "postgresql+psycopg://" + normalized.removeprefix("postgres://")
    elif normalized.startswith("postgresql://"):
        normalized = "postgresql+psycopg://" + normalized.removeprefix("postgresql://")
    return normalized


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    clinicaltrials_api_base_url: str = "https://clinicaltrials.gov/api/v2"
    clinicaltrials_timeout_seconds: float = Field(default=10.0, gt=0)
    clinicaltrials_page_size: int = Field(default=20, ge=1, le=1000)
    clinicaltrials_freshness_years: int = Field(default=2, ge=0, le=20)
    exclude_unknown_by_default: bool = True
    database_url: str = "sqlite:///./trialbridge.db"

    @field_validator("database_url", mode="before")
    @classmethod
    def configure_database_url(cls, value: object) -> str:
        try:
            return normalize_database_url(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("DATABASE_URL is invalid.") from exc


@lru_cache
def get_settings() -> Settings:
    return Settings()
