"""Production configuration must not silently use local or wildcard settings."""

import pytest
from pydantic import ValidationError

from backend.config import Settings


def make_settings(**overrides):
    values = {
        "app_env": "production",
        "database_url": "postgresql+psycopg://dbuser:dbpass@db.example.test:5432/vmh",
        "direct_url": "postgresql+psycopg://dbuser:dbpass@direct.example.test:5432/vmh",
        "jwt_secret_key": "9f0b1df0dc3047d48b46f976a7e548f00f55d3246d3e5d9f",
        "frontend_origins": "https://nanhku-mandal-tola.vercel.app",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_configuration_accepts_explicit_postgres_and_https_origin():
    settings = make_settings()
    assert settings.cors_origins == ["https://nanhku-mandal-tola.vercel.app"]


@pytest.mark.parametrize(
    "override",
    [
        {"database_url": "sqlite:///./app.db"},
        {"direct_url": "sqlite:///./app.db"},
        {"database_url": "postgresql+psycopg://dbuser:dbpass@pooler.example.test:6543/vmh?pgbouncer=true"},
        {"direct_url": "postgresql://dbuser:dbpass@direct.example.test:5432/vmh"},
        {"jwt_secret_key": "CHANGE_ME_with_a_long_but_unusable_placeholder_secret"},
        {"frontend_origins": "*"},
        {"frontend_origins": "http://nanhku-mandal-tola.vercel.app"},
        {"frontend_origins": "https://nanhku-mandal-tola.vercel.app/extra-path"},
    ],
)
def test_production_configuration_rejects_unsafe_settings(override):
    with pytest.raises(ValidationError):
        make_settings(**override)
