from functools import lru_cache
from urllib.parse import urlsplit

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
    app_env: str = "development"
    frontend_base_url: str = "http://localhost:3000"
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"
    google_authorization_endpoint: str = (
        "https://accounts.google.com/o/oauth2/v2/auth"
    )
    google_token_endpoint: str = "https://oauth2.googleapis.com/token"
    session_secret: str | None = None
    session_cookie_name: str = "trialbridge_session"
    session_cookie_secure: bool = False
    session_max_age: int = Field(default=28800, ge=300, le=86400)
    initial_admin_email: str | None = None

    @field_validator("database_url", mode="before")
    @classmethod
    def configure_database_url(cls, value: object) -> str:
        try:
            return normalize_database_url(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("DATABASE_URL is invalid.") from exc

    @field_validator("frontend_base_url", "google_redirect_uri", mode="after")
    @classmethod
    def validate_http_url(cls, value: str, info) -> str:
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(f"{info.field_name} must be an HTTP(S) URL.")
        return value.rstrip("/")

    def validate_authentication_for_startup(self) -> None:
        missing = [
            name
            for name, value in (
                ("GOOGLE_CLIENT_ID", self.google_client_id),
                ("GOOGLE_CLIENT_SECRET", self.google_client_secret),
                ("SESSION_SECRET", self.session_secret),
                ("FRONTEND_BASE_URL", self.frontend_base_url),
            )
            if not value
        ]
        if self.app_env.lower() == "production":
            if missing:
                raise ValueError(
                    "Production authentication configuration is incomplete: "
                    + ", ".join(missing)
                )
            if not self.session_cookie_secure:
                raise ValueError(
                    "SESSION_COOKIE_SECURE must be true in production."
                )
            if len(self.session_secret or "") < 32:
                raise ValueError(
                    "SESSION_SECRET must contain at least 32 characters in production."
                )
            if not self.frontend_base_url.startswith("https://"):
                raise ValueError("FRONTEND_BASE_URL must use HTTPS in production.")
            if not self.google_redirect_uri.startswith("https://"):
                raise ValueError("GOOGLE_REDIRECT_URI must use HTTPS in production.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
