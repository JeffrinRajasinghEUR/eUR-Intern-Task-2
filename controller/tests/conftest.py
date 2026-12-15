"""Shared fixtures: every test gets a fresh in-memory SQLite database."""
from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401  (register tables)
from app.database.base import Base
from app.database.session import build_engine


@pytest.fixture
def db() -> Iterator[Session]:
    engine = build_engine(":memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
