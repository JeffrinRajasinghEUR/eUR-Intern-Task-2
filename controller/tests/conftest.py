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


# ---- API fixtures ------------------------------------------------------------
from fastapi.testclient import TestClient  # noqa: E402

from app.database.session import get_db  # noqa: E402
from app.grpc_client import get_device_client  # noqa: E402
from app.grpc_client.fake import FakeDeviceClient  # noqa: E402
from app.main import app  # noqa: E402

DEVICE_IPS = ["172.28.0.11", "172.28.0.12", "172.28.0.13"]


@pytest.fixture
def fake_client() -> FakeDeviceClient:
    """Three fake devices: AP-001..AP-003 at the IPs above. Other IPs are unreachable."""
    return FakeDeviceClient(DEVICE_IPS)


@pytest.fixture
def api(tmp_path, fake_client) -> Iterator[TestClient]:
    """TestClient wired to a throw-away SQLite file and the fake device client."""
    engine = build_engine(str(tmp_path / "test.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db() -> Iterator[Session]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_device_client] = lambda: fake_client
    yield TestClient(app)  # no `with`: skips lifespan, so the real DB is never touched
    app.dependency_overrides.clear()
    engine.dispose()
