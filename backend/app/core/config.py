from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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


@lru_cache
def get_settings() -> Settings:
    return Settings()
