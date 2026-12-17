"""Tests for the background HealthMonitor, failure isolation, and lifespan shutdown."""
import asyncio
import logging
import time
from contextlib import suppress

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

import app.main as main_mod
from app.core.config import Settings
from app.database.base import Base
from app.database.session import build_engine, get_db
from app.grpc_client import get_device_client
from app.grpc_client.base import DeviceConfig
from app.grpc_client.fake import FakeDeviceClient
from app.models import HealthStatus, SyncStatus
from app.repositories.device_repository import DeviceRepository
from app.services.device_service import DeviceService
from app.services.health_monitor import HealthMonitor
from tests.conftest import DEVICE_IPS



@pytest.fixture
def monitor_env(tmp_path):
    engine = build_engine(str(tmp_path / "monitor.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    fake = FakeDeviceClient(DEVICE_IPS)
    settings = Settings(
        device_client="fake",
        echo_interval_seconds=0.05,
        echo_timeout_seconds=0.1,
        offline_after_failures=2,
    )
    monitor = HealthMonitor(factory, fake, settings)

    def make_service():
        db = factory()
        return DeviceService(DeviceRepository(db), fake, settings), db

    yield monitor, make_service, fake, factory, settings
    engine.dispose()


async def _onboard(make_service, ip: str):
    svc, db = make_service()
    try:
        return await svc.onboard(ip, 50051)
    finally:
        db.close()


@pytest.mark.asyncio
async def test_monitor_marks_offline_after_two_failures_and_recovers(monitor_env, caplog):
    monitor, make_service, fake, _, _ = monitor_env
    dev = await _onboard(make_service, DEVICE_IPS[0])

    # Healthy echo logs device_id and config_version at INFO
    with caplog.at_level(logging.INFO):
        await monitor.run_cycle()
    assert "echo succeeded" in caplog.text

    # 1st failure: stays ONLINE, consecutive_failures == 1, no new history
    fake.set_reachable(DEVICE_IPS[0], False)
    await monitor.run_cycle()
    svc, db = make_service()
    try:
        d = svc.get_device(dev.id)
        assert d.health_status == HealthStatus.ONLINE
        assert d.consecutive_failures == 1
        assert d.sync_status == SyncStatus.SYNCED
        assert len(svc.get_history(dev.id, 10, 0)) == 1
    finally:
        db.close()

    # 2nd failure: transitions to OFFLINE; synced device stays SYNCED
    await monitor.run_cycle()
    # 3rd failure: still OFFLINE, no duplicate history row
    await monitor.run_cycle()
    svc, db = make_service()
    try:
        d = svc.get_device(dev.id)
        assert d.health_status == HealthStatus.OFFLINE
        assert d.consecutive_failures == 3
        assert d.sync_status == SyncStatus.SYNCED
        history = svc.get_history(dev.id, 10, 0)
        assert [(h.previous_status, h.current_status) for h in history] == [
            (HealthStatus.ONLINE, HealthStatus.OFFLINE),
            (HealthStatus.UNKNOWN, HealthStatus.ONLINE),
        ]
    finally:
        db.close()

    # Recovery: returns ONLINE, resets counter, appends history
    fake.set_reachable(DEVICE_IPS[0], True)
    await monitor.run_cycle()
    svc, db = make_service()
    try:
        d = svc.get_device(dev.id)
        assert d.health_status == HealthStatus.ONLINE
        assert d.consecutive_failures == 0
        history = svc.get_history(dev.id, 10, 0)
        assert history[0].current_status == HealthStatus.ONLINE
        assert history[0].previous_status == HealthStatus.OFFLINE
    finally:
        db.close()


@pytest.mark.asyncio
async def test_monitor_reconciles_pending_config_and_drift_on_echo(monitor_env):
    monitor, make_service, fake, _, _ = monitor_env
    d1 = await _onboard(make_service, DEVICE_IPS[0])
    d2 = await _onboard(make_service, DEVICE_IPS[1])

    svc, db = make_service()
    try:
        # d1: edit while unreachable -> pending push
        fake.set_reachable(DEVICE_IPS[0], False)
        await svc.update_config(d1.id, {"ssid": "Healed-SSID", "vlan_id": 33})
        # d2: sync v1, then wipe device back to v0 (drift)
        await svc.update_config(d2.id, {"ssid": "Keep-Me"})
        fake.device(DEVICE_IPS[1]).config = DeviceConfig(
            version=0, ssid="Default-SSID", vlan_id=1, device_type="access-point"
        )
    finally:
        db.close()

    fake.set_reachable(DEVICE_IPS[0], True)
    await monitor.run_cycle()

    svc, db = make_service()
    try:
        r1 = svc.get_device(d1.id)
        r2 = svc.get_device(d2.id)
        assert r1.sync_status == SyncStatus.SYNCED and r1.applied_config_version == 1
        assert fake.device(DEVICE_IPS[0]).config.ssid == "Healed-SSID"
        assert r2.sync_status == SyncStatus.SYNCED and r2.applied_config_version == 1
        assert fake.device(DEVICE_IPS[1]).config.ssid == "Keep-Me"
    finally:
        db.close()


@pytest.mark.asyncio
async def test_monitor_isolates_failures_and_timeouts_across_devices(monitor_env):
    monitor, make_service, fake, _, _ = monitor_env
    d_bad = await _onboard(make_service, DEVICE_IPS[0])
    d_hang = await _onboard(make_service, DEVICE_IPS[1])
    d_good = await _onboard(make_service, DEVICE_IPS[2])

    original_echo = fake.echo

    async def flaky_echo(ip: str, port: int):
        if ip == DEVICE_IPS[0]:
            raise RuntimeError("unexpected client crash")
        if ip == DEVICE_IPS[1]:
            await asyncio.sleep(1.0)  # exceeds echo_timeout_seconds=0.1
        return await original_echo(ip, port)

    fake.echo = flaky_echo

    await monitor.run_cycle()
    await monitor.run_cycle()

    svc, db = make_service()
    try:
        assert svc.get_device(d_bad.id).health_status == HealthStatus.OFFLINE
        assert svc.get_device(d_hang.id).health_status == HealthStatus.OFFLINE
        assert svc.get_device(d_good.id).health_status == HealthStatus.ONLINE
        assert svc.get_device(d_good.id).consecutive_failures == 0
    finally:
        db.close()


@pytest.mark.asyncio
async def test_monitor_periodic_loop_and_cancellation(monitor_env):
    monitor, make_service, fake, _, _ = monitor_env
    await _onboard(make_service, DEVICE_IPS[0])

    echo_calls = 0
    original_echo = fake.echo

    async def counted_echo(ip: str, port: int):
        nonlocal echo_calls
        echo_calls += 1
        return await original_echo(ip, port)

    fake.echo = counted_echo

    task = asyncio.create_task(monitor.run_forever())
    await asyncio.sleep(0.14)  # 0.05s interval -> startup + ~2 cycles
    assert echo_calls >= 2

    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    assert task.done()


@pytest.mark.asyncio
async def test_rest_requests_stay_responsive_during_slow_echo_cycle(tmp_path):
    engine = build_engine(str(tmp_path / "resp.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    fake = FakeDeviceClient(DEVICE_IPS)
    settings = Settings(device_client="fake", echo_interval_seconds=60, echo_timeout_seconds=0.5)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main_mod.app.dependency_overrides[get_db] = override_db
    main_mod.app.dependency_overrides[get_device_client] = lambda: fake
    try:
        svc = DeviceService(DeviceRepository(factory()), fake, settings)
        await svc.onboard(DEVICE_IPS[0], 50051)

        original_echo = fake.echo

        async def slow_echo(ip: str, port: int):
            await asyncio.sleep(0.3)
            return await original_echo(ip, port)

        fake.echo = slow_echo
        monitor = HealthMonitor(factory, fake, settings)
        cycle_task = asyncio.create_task(monitor.run_cycle())
        await asyncio.sleep(0.02)

        started = time.monotonic()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main_mod.app), base_url="http://test") as c:
            res = await c.get("/api/devices")
        elapsed = time.monotonic() - started
        assert res.status_code == 200
        assert elapsed < 0.15  # did not wait for the 0.3s echo cycle
        await cycle_task
    finally:
        main_mod.app.dependency_overrides.clear()
        engine.dispose()


def test_lifespan_starts_and_cancels_monitor_task(tmp_path, monkeypatch):
    engine = build_engine(str(tmp_path / "lifespan.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    fake = FakeDeviceClient(DEVICE_IPS)
    settings = Settings(device_client="fake", echo_interval_seconds=0.05, echo_timeout_seconds=0.1)

    monkeypatch.setattr(main_mod, "SessionLocal", factory)
    monkeypatch.setattr(main_mod, "init_db", lambda: None)
    monkeypatch.setattr(main_mod, "get_settings", lambda: settings)
    main_mod.app.dependency_overrides[get_device_client] = lambda: fake

    try:
        with TestClient(main_mod.app) as client:
            assert client.get("/healthz").status_code == 200
            task = main_mod.app.state.monitor_task
            assert not task.done()
        assert task.done()
    finally:
        main_mod.app.dependency_overrides.clear()
        engine.dispose()
