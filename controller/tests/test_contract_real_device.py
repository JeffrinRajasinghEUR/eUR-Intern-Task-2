"""Contract test: the real controller client against the REAL device program.

Starts device/app/main.py as a subprocess (own SQLite file, free port) and runs the
controller's GrpcDeviceClient against it. Proves both sides agree on device.proto.
"""
import asyncio
import os
import socket
import sqlite3
import subprocess
import sys
import time

import pytest
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.database.base import Base
from app.database.session import build_engine
from app.grpc_client.base import DeviceConfig
from app.grpc_client.errors import DeviceUnreachableError
from app.grpc_client.grpc_device_client import GrpcDeviceClient
from app.models import HealthStatus, SyncStatus
from app.repositories.device_repository import DeviceRepository
from app.services.device_service import DeviceService
from app.services.health_monitor import HealthMonitor
from tests.conftest import ROOT, ensure_stubs

pytestmark = pytest.mark.asyncio


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class RealDevice:
    def __init__(self, tmp_path, device_id="AP-042"):
        self.db = str(tmp_path / "device.db")
        self.port = _free_port()
        self.device_id = device_id
        self.proc: subprocess.Popen | None = None

    def start(self) -> None:
        env = {**os.environ, "DEVICE_ID": self.device_id, "DEVICE_DB_PATH": self.db,
               "DEVICE_GRPC_PORT": str(self.port), "LOG_LEVEL": "WARNING"}
        self.proc = subprocess.Popen([sys.executable, "-m", "app.main"], cwd=ROOT / "device",
                                     env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 10
        while time.time() < deadline:
            with socket.socket() as s:
                s.settimeout(0.2)
                if s.connect_ex(("127.0.0.1", self.port)) == 0:
                    return
            time.sleep(0.1)
        raise RuntimeError("real device did not start")

    def stop(self) -> None:
        if self.proc:
            self.proc.terminate()
            self.proc.wait(timeout=10)
            self.proc = None


@pytest.fixture
def real_device(tmp_path):
    ensure_stubs(ROOT / "device" / "app" / "generated")
    dev = RealDevice(tmp_path)
    dev.start()
    yield dev
    dev.stop()


@pytest.fixture
def client():
    return GrpcDeviceClient(request_timeout=3.0, echo_timeout=2.0)


async def test_identity_and_defaults_from_real_device(real_device, client):
    info = await client.get_device_info("127.0.0.1", real_device.port)
    assert info.device_id == "AP-042"
    assert info.model == "SimAP-100"
    assert info.config.version == 0
    assert info.config.ssid == "Default-SSID" and info.config.vlan_id == 1


async def test_push_and_read_back_roundtrip(real_device, client):
    cfg = DeviceConfig(version=1, device_name="Lobby AP", mac_address="02:aa:bb:cc:dd:ee",
                       ssid="Corp-WiFi", vlan_id=10, location="Lobby", device_type="switch")
    ack = await client.apply_configuration("127.0.0.1", real_device.port, cfg)
    assert ack.success and ack.applied_version == 1
    live = await client.get_configuration("127.0.0.1", real_device.port)
    assert live == cfg


async def test_idempotent_stale_and_invalid_against_real_validation(real_device, client):
    ip, port = "127.0.0.1", real_device.port
    assert (await client.apply_configuration(ip, port, DeviceConfig(version=2, ssid="A"))).success
    again = await client.apply_configuration(ip, port, DeviceConfig(version=2, ssid="A"))
    assert again.success                                                   # ALREADY_APPLIED
    stale = await client.apply_configuration(ip, port, DeviceConfig(version=1, ssid="Old"))
    assert not stale.success and stale.applied_version == 2
    bad = await client.apply_configuration(ip, port, DeviceConfig(version=3, vlan_id=9999))
    assert not bad.success and "vlan_id" in bad.message and bad.applied_version == 2


async def test_cleared_field_really_clears_on_the_device(real_device, client):
    ip, port = "127.0.0.1", real_device.port
    await client.apply_configuration(ip, port, DeviceConfig(version=1, ssid="A", location="Lobby"))
    await client.apply_configuration(ip, port, DeviceConfig(version=2, ssid="A"))
    assert (await client.get_configuration(ip, port)).location is None


async def test_echo_reports_version(real_device, client):
    await client.apply_configuration("127.0.0.1", real_device.port, DeviceConfig(version=7, ssid="A"))
    echo = await client.echo("127.0.0.1", real_device.port)
    assert (echo.device_id, echo.config_version) == ("AP-042", 7)


async def test_stop_then_restart_device_unreachable_then_back_with_data(real_device, client):
    ip, port = "127.0.0.1", real_device.port
    await client.apply_configuration(ip, port, DeviceConfig(version=5, ssid="Persisted"))
    real_device.stop()
    with pytest.raises(DeviceUnreachableError):
        await client.echo(ip, port)
    real_device.start()                                                   # same DB file, same port
    echo = await client.echo(ip, port)
    assert echo.config_version == 5
    assert (await client.get_configuration(ip, port)).ssid == "Persisted"


async def test_reconcile_real_device_after_restart_and_volume_wipe(real_device, client, tmp_path):
    engine = build_engine(str(tmp_path / "controller.db"))
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    try:
        service = DeviceService(DeviceRepository(session), client, Settings())
        device = await service.onboard("127.0.0.1", real_device.port)

        # Stop the real device, edit config -> saved as DEVICE_UNREACHABLE
        real_device.stop()
        pending = await service.update_config(device.id, {"ssid": "After-Restart", "vlan_id": 42})
        assert not pending.delivered
        assert pending.device.sync_status == SyncStatus.DEVICE_UNREACHABLE
        assert pending.device.configuration.config_version == 1
        assert pending.device.applied_config_version == 0

        # Restart the real device and reconcile -> device DB receives v1
        real_device.start()
        healed = await service.reconcile(device.id)
        assert healed is not None and healed.delivered is True
        assert healed.device.sync_status == SyncStatus.SYNCED
        assert healed.device.applied_config_version == 1

        with sqlite3.connect(real_device.db) as conn:
            row = conn.execute("SELECT config_version, ssid, vlan_id FROM applied_config").fetchone()
        assert row == (1, "After-Restart", 42)
        assert await service.reconcile(device.id) is None

        # Simulate a wiped device volume (fresh v0 DB); echo detects drift and reconcile restores v1
        real_device.stop()
        os.remove(real_device.db)
        real_device.start()
        echo = await client.echo("127.0.0.1", real_device.port)
        assert echo.config_version == 0

        restored = await service.reconcile(device.id, reported_version=echo.config_version)
        assert restored is not None and restored.delivered is True
        assert restored.device.sync_status == SyncStatus.SYNCED
        with sqlite3.connect(real_device.db) as conn:
            row = conn.execute("SELECT config_version, ssid, vlan_id FROM applied_config").fetchone()
        assert row == (1, "After-Restart", 42)
    finally:
        session.close()
        engine.dispose()


async def test_health_monitor_real_device_offline_and_auto_reconcile(real_device, client, tmp_path):
    engine = build_engine(str(tmp_path / "monitor_contract.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = Settings(echo_timeout_seconds=0.5, offline_after_failures=2)
    monitor = HealthMonitor(factory, client, settings)

    db = factory()
    try:
        service = DeviceService(DeviceRepository(db), client, settings)
        device = await service.onboard("127.0.0.1", real_device.port)

        # Stop the device and save a pending config while it is down
        real_device.stop()
        await service.update_config(device.id, {"ssid": "Auto-Synced", "vlan_id": 77})
    finally:
        db.close()

    # 1st failed echo keeps ONLINE
    await monitor.run_cycle()
    db = factory()
    try:
        d = DeviceRepository(db).get(device.id)
        assert d.health_status == HealthStatus.ONLINE and d.consecutive_failures == 1
    finally:
        db.close()

    # 2nd failed echo marks OFFLINE
    await monitor.run_cycle()
    db = factory()
    try:
        d = DeviceRepository(db).get(device.id)
        assert d.health_status == HealthStatus.OFFLINE and d.consecutive_failures == 2
        assert d.sync_status == SyncStatus.DEVICE_UNREACHABLE
    finally:
        db.close()

    # Restart device -> next echo restores ONLINE and pushes pending config to device DB
    real_device.start()
    await monitor.run_cycle()
    db = factory()
    try:
        repo = DeviceRepository(db)
        d = repo.get(device.id)
        assert d.health_status == HealthStatus.ONLINE and d.consecutive_failures == 0
        assert d.sync_status == SyncStatus.SYNCED and d.applied_config_version == 1
        assert [h.current_status for h in repo.history(device.id, 10, 0)] == [
            HealthStatus.ONLINE,
            HealthStatus.OFFLINE,
            HealthStatus.ONLINE,
        ]
    finally:
        db.close()

    with sqlite3.connect(real_device.db) as conn:
        row = conn.execute("SELECT config_version, ssid, vlan_id FROM applied_config").fetchone()
    assert row == (1, "Auto-Synced", 77)
    engine.dispose()
