"""Isolated SQLite fixtures for database tests."""

import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./unused-test-config.db")
os.environ.setdefault("DIRECT_URL", "sqlite:///./unused-test-config.db")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-with-at-least-thirty-two-characters")

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.db import Base
from backend import models  # noqa: F401 - registers tables on Base.metadata
from backend.limiter import limiter


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def db_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()
