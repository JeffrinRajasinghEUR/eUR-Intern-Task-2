"""Fixtures. Stubs are generated on demand, so a fresh clone can run the tests."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GENERATED = ROOT / "device" / "app" / "generated"
PROTO = ROOT / "proto" / "device.proto"


def _ensure_stubs() -> None:
    stub = GENERATED / "device_pb2_grpc.py"
    if not stub.exists() or stub.stat().st_mtime < PROTO.stat().st_mtime:
        subprocess.run(
            ["sh", str(ROOT / "scripts" / "gen_protos.sh"), str(GENERATED)],
            check=True, env={**os.environ, "PYTHON": sys.executable},
        )


_ensure_stubs()  # must run at import time, before test modules import app.generated

import grpc  # noqa: E402

from app.config import Settings  # noqa: E402
from app.database import DeviceDatabase, Identity  # noqa: E402
from app.device_service import DeviceService, default_config  # noqa: E402
from app.generated import device_pb2_grpc as pb_grpc  # noqa: E402
from app.grpc_server import build_server  # noqa: E402


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(device_id="AP-001", db_path=str(tmp_path / "device.db"))


def make_db(settings: Settings) -> DeviceDatabase:
    db = DeviceDatabase(settings.db_path)
    db.initialise(Identity(settings.device_id, settings.model, settings.firmware_version),
                  default_config(settings))
    return db


@pytest.fixture
def db(settings) -> DeviceDatabase:
    return make_db(settings)


@pytest.fixture
def service(db) -> DeviceService:
    return DeviceService(db)


@pytest.fixture
def grpc_stub(service):
    """A real gRPC server on a free local port plus a connected client stub."""
    server, port = build_server(service, "127.0.0.1", 0, max_workers=4)
    server.start()
    channel = grpc.insecure_channel(f"127.0.0.1:{port}")
    yield pb_grpc.DeviceServiceStub(channel)
    channel.close()
    server.stop(grace=None).wait()
