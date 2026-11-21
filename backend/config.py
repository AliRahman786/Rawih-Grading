import os
from functools import lru_cache
from typing import Any, List, Optional, Union

INSECURE_DEV_FALLBACK_SECRET = "rawih-dev-ephemeral-key-override-in-production"

try:
    from pydantic import field_validator
    from pydantic_settings import BaseSettings, SettingsConfigDict
    _HAS_PYDANTIC_SETTINGS = True
except ImportError:
    _HAS_PYDANTIC_SETTINGS = False

    class BaseSettings:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
            if hasattr(self, "model_post_init"):
                self.model_post_init(None)

    def SettingsConfigDict(**kwargs):
        return kwargs

    def field_validator(*args, **kwargs):
        return lambda f: f


def normalize_database_url(raw_url: str) -> str:
    """
    Normalizes PostgreSQL connection strings (including Neon `postgres://` or `postgresql://`)
    to `postgresql+psycopg2://` for SQLAlchemy 2.0 compatibility.
    Preserves query parameters such as `?sslmode=require`.
    """
    url = (raw_url or "").strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


class Settings(BaseSettings):
    """
    Application Settings loaded from environment variables or .env file.
    Refuses to start in production mode if SECRET_KEY (or JWT_SECRET_KEY) is missing or uses the development fallback.
    """
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

    # General
    PROJECT_NAME: str = os.getenv("PROJECT_NAME", "RawihGrading API")
    VERSION: str = os.getenv("VERSION", "1.0.0")
    DESCRIPTION: str = "Islamic Hadith Narrator Research & Jarh wa Ta'dil Backend Platform"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = os.getenv("DEBUG", "false").lower() in ("1", "true", "yes")
    API_V1_PREFIX: str = "/api/v1"
    JWT_SECRET_KEY: Optional[str] = os.getenv("JWT_SECRET_KEY")
    SECRET_KEY: str = os.getenv("SECRET_KEY") or os.getenv("JWT_SECRET_KEY") or INSECURE_DEV_FALLBACK_SECRET

    # Google Cloud Configuration
    GCP_PROJECT_ID: str = os.getenv("GCP_PROJECT_ID", "")
    GCS_BUCKET_NAME: str = os.getenv("GCS_BUCKET_NAME", "rawih-books-bucket")
    GCS_EPUB_PREFIX: str = os.getenv("GCS_EPUB_PREFIX", "search-data")
    GCS_PDF_PREFIX: str = os.getenv("GCS_PDF_PREFIX", "digital-library")

    # CORS Settings
    ALLOWED_ORIGINS: Union[str, List[str]] = [
        "http://localhost",
        "http://localhost:8000",
        "http://localhost:3000"
    ]

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            stripped = v.strip()
            if stripped == "*":
                return ["*"]
            if not stripped.startswith("["):
                return [i.strip() for i in stripped.split(",") if i.strip()]
            return stripped  # type: ignore
        elif isinstance(v, list):
            return v
        raise ValueError(v)

    # PostgreSQL Database Connection
    POSTGRES_USER: str = os.getenv("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "")
    POSTGRES_SERVER: str = os.getenv("POSTGRES_SERVER", "localhost")
    POSTGRES_PORT: int = int(os.getenv("POSTGRES_PORT", "5432"))
    POSTGRES_DB: str = os.getenv("POSTGRES_DB", "rawihgrading")
    DATABASE_URL: Optional[str] = os.getenv("DATABASE_URL")

    # SQLAlchemy Engine Pool Settings
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_PRE_PING: bool = True
    DB_POOL_TIMEOUT: int = 30

    # Structured Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FORMAT: str = os.getenv("LOG_FORMAT", "json")

    def model_post_init(self, __context: Any) -> None:
        fields_set = getattr(self, "model_fields_set", set())
        current_secret = (self.SECRET_KEY or "").strip()
        if not current_secret or ("SECRET_KEY" not in fields_set and current_secret == INSECURE_DEV_FALLBACK_SECRET):
            jwt_fallback = (self.JWT_SECRET_KEY or os.getenv("JWT_SECRET_KEY") or "").strip()
            if jwt_fallback:
                self.SECRET_KEY = jwt_fallback

        if str(self.ENVIRONMENT).lower().strip() == "production":
            self.validate_production_security()

    def validate_production_security(self) -> None:
        """
        Ensures production deployments never use the development fallback secret or an empty/weak key.
        """
        env = str(self.ENVIRONMENT or os.getenv("ENVIRONMENT", "development")).lower().strip()
        if env == "production":
            secret = (self.SECRET_KEY or "").strip()
            if (
                not secret
                or secret == INSECURE_DEV_FALLBACK_SECRET
                or secret == "CHANGE_ME_GENERATE_WITH_OPENSSL_RAND_HEX_32"
                or len(secret) < 16
            ):
                raise RuntimeError(
                    "BLOCKED: Production environment refuses to start with an insecure default or missing SECRET_KEY. "
                    "Set a strong cryptographic SECRET_KEY or JWT_SECRET_KEY (>= 16 characters) in your environment."
                )

    def get_database_url(self) -> str:
        """
        Returns the configured DATABASE_URL (normalized to postgresql+psycopg2://)
        or constructs it dynamically from individual PostgreSQL credentials.
        """
        if self.DATABASE_URL:
            return normalize_database_url(self.DATABASE_URL)
        password_section = f":{self.POSTGRES_PASSWORD}" if self.POSTGRES_PASSWORD else ""
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}{password_section}@"
            f"{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


@lru_cache()
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
