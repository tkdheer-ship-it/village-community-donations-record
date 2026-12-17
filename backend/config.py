"""Environment-backed application settings."""

from functools import lru_cache
from urllib.parse import parse_qsl, urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Nanhku Mandal Tola"
    app_env: str = "development"
    api_prefix: str = "/api"
    database_url: str
    direct_url: str
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = Field(default=30, gt=0)
    frontend_origins: str = "http://localhost:5500,http://127.0.0.1:5500"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("database_url", "direct_url")
    @classmethod
    def validate_database_url_driver(cls, value: str) -> str:
        if value.startswith("postgresql://"):
            raise ValueError("PostgreSQL URLs must use the postgresql+psycopg:// driver.")
        if not value.startswith(("postgresql+psycopg://", "sqlite:///")):
            raise ValueError("Database URL must use postgresql+psycopg:// or sqlite:///.")
        if any(key.casefold() == "pgbouncer" for key, _ in parse_qsl(urlsplit(value).query)):
            raise ValueError("Remove the unsupported pgbouncer query parameter from database URLs.")
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.app_env.casefold() not in {"production", "prod"}:
            return self
        if not self.database_url.startswith("postgresql+psycopg://"):
            raise ValueError("Production must use PostgreSQL via psycopg.")
        if not self.direct_url.startswith("postgresql+psycopg://"):
            raise ValueError("Production DIRECT_URL must use PostgreSQL via psycopg.")
        if self.jwt_secret_key.casefold().startswith(("replace-", "change-me", "change_me", "changeme", "your-")):
            raise ValueError("Set a generated JWT_SECRET_KEY before production startup.")
        origins = self.cors_origins
        if not origins or "*" in origins:
            raise ValueError("Production FRONTEND_ORIGINS must list explicit HTTPS origins.")
        for origin in origins:
            parsed = urlsplit(origin)
            if parsed.scheme != "https" or not parsed.netloc or parsed.path or parsed.query or parsed.fragment:
                raise ValueError("Each production frontend origin must be an HTTPS origin without a path.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
