"""Unit tests for configuration reconciliation and drift detection."""
import asyncio
import logging

import pytest
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.database.base import Base
from app.database.session import build_engine
from app.grpc_client.base import DeviceConfig
from app.grpc_client.errors import DeviceProtocolError
from app.grpc_client.fake import FakeDeviceClient
from app.models import SyncStatus
from app.repositories.device_repository import DeviceRepository
from app.services.device_service import DeviceService
from tests.conftest import DEVICE_IPS

pytestmark = pytest.mark.asyncio
IP = DEVICE_IPS[0]


@pytest.fixture
def svc_env(tmp_path):
    engine = build_engine(str(tmp_path / "controller.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    fake = FakeDeviceClient(DEVICE_IPS)
    settings = Settings(device_client="fake")

    def make_service() -> tuple[DeviceService, object]:
        session = factory()
        return DeviceService(DeviceRepository(session), fake, settings), session

    yield make_service, fake
    engine.dispose()


async def _onboard(make_service, ip: str = IP):
    service, session = make_service()
    try:
        return await service.onboard(ip, 50051)
    finally:
        session.close()


async def test_reconcile_when_already_synced_does_nothing(svc_env):
    make_service, fake = svc_env
    device = await _onboard(make_service)

    service, session = make_service()
    try:
        assert await service.reconcile(device.id) is None
        assert len(fake.device(IP).applied_log) == 0

        await service.update_config(device.id, {"ssid": "Synced-SSID"})
        assert len(fake.device(IP).applied_log) == 1

        assert await service.reconcile(device.id) is None
        assert len(fake.device(IP).applied_log) == 1
    finally:
        session.close()


async def test_reconcile_recovers_unreachable_device_with_single_push(svc_env):
    make_service, fake = svc_env
    device = await _onboard(make_service)

    service, session = make_service()
    try:
        fake.set_reachable(IP, False)
        failed = await service.update_config(device.id, {"ssid": "Recovered", "vlan_id": 25})
        assert not failed.delivered
        assert failed.device.sync_status == SyncStatus.DEVICE_UNREACHABLE
        assert failed.device.applied_config_version == 0
        assert len(fake.device(IP).applied_log) == 0

        fake.set_reachable(IP, True)
        res = await service.reconcile(device.id)
        assert res is not None and res.delivered is True
        assert res.device.sync_status == SyncStatus.SYNCED
        assert res.device.applied_config_version == 1
        assert res.device.configuration.config_version == 1
        assert len(fake.device(IP).applied_log) == 1
        assert fake.device(IP).config.ssid == "Recovered"
        assert fake.device(IP).config.vlan_id == 25

        # Subsequent reconcile is a no-op
        assert await service.reconcile(device.id) is None
        assert len(fake.device(IP).applied_log) == 1
    finally:
        session.close()


async def test_reconcile_handles_idempotent_already_applied_recovery(svc_env):
    make_service, fake = svc_env
    device = await _onboard(make_service)

    service, session = make_service()
    try:
        fake.set_reachable(IP, False)
        await service.update_config(device.id, {"ssid": "Applied-Earlier"})
        # Simulate device having received v1 before its ack was lost
        fake.set_reachable(IP, True)
        fake.device(IP).config = DeviceConfig(version=1, ssid="Applied-Earlier", vlan_id=1, device_type="access-point")

        res = await service.reconcile(device.id)
        assert res is not None and res.delivered is True
        assert res.device.sync_status == SyncStatus.SYNCED
        assert res.device.applied_config_version == 1
    finally:
        session.close()


async def test_reconcile_detects_drift_when_device_version_is_lower(svc_env, caplog):
    make_service, fake = svc_env
    device = await _onboard(make_service)

    service, session = make_service()
    try:
        await service.update_config(device.id, {"ssid": "Corp", "vlan_id": 10})
        await service.update_config(device.id, {"location": "Floor-2"})
        assert service.get_device(device.id).sync_status == SyncStatus.SYNCED

        # Simulate wiped device volume returning to version 0
        fake.device(IP).config = DeviceConfig(version=0, ssid="Default-SSID", vlan_id=1, device_type="access-point")

        with caplog.at_level(logging.WARNING):
            res = await service.reconcile(device.id, reported_version=0)

        assert res is not None and res.delivered is True
        assert res.device.sync_status == SyncStatus.SYNCED
        assert res.device.applied_config_version == 2
        assert fake.device(IP).config.version == 2
        assert fake.device(IP).config.ssid == "Corp"
        assert fake.device(IP).config.location == "Floor-2"
        assert "drift" in caplog.text.lower()
    finally:
        session.close()


async def test_reconcile_detects_drift_when_device_version_is_higher_and_logs_stale(svc_env, caplog):
    make_service, fake = svc_env
    device = await _onboard(make_service)

    service, session = make_service()
    try:
        await service.update_config(device.id, {"ssid": "Corp"})
        # Device manually bumped out-of-band to version 5
        fake.device(IP).config = DeviceConfig(version=5, ssid="Manual", vlan_id=1, device_type="access-point")

        with caplog.at_level(logging.WARNING):
            res = await service.reconcile(device.id, reported_version=5)

        assert res is not None and res.delivered is False
        assert res.device.sync_status == SyncStatus.OUT_OF_SYNC
        assert res.device.applied_config_version == 5
        assert "stale" in caplog.text.lower()
    finally:
        session.close()


async def test_rejected_push_stays_out_of_sync_and_succeeds_on_retry(svc_env, caplog):
    make_service, fake = svc_env
    device = await _onboard(make_service)

    service, session = make_service()
    try:
        fake.reject_next_apply(IP, "flash busy")
        first = await service.update_config(device.id, {"ssid": "Retry-Me"})
        assert not first.delivered and first.device.sync_status == SyncStatus.OUT_OF_SYNC

        fake.reject_next_apply(IP, "still busy")
        with caplog.at_level(logging.WARNING):
            second = await service.reconcile(device.id)
        assert second is not None and not second.delivered
        assert second.device.sync_status == SyncStatus.OUT_OF_SYNC
        assert "still busy" in caplog.text

        # Third attempt (no rejection queued) heals the device
        third = await service.reconcile(device.id)
        assert third is not None and third.delivered is True
        assert third.device.sync_status == SyncStatus.SYNCED
        assert third.device.applied_config_version == 1
        assert fake.device(IP).config.ssid == "Retry-Me"
    finally:
        session.close()


async def test_protocol_error_during_reconcile_stays_out_of_sync_and_retries(svc_env, monkeypatch, caplog):
    make_service, fake = svc_env
    device = await _onboard(make_service)

    service, session = make_service()
    try:
        fake.set_reachable(IP, False)
        await service.update_config(device.id, {"ssid": "Proto-Recovery"})
        fake.set_reachable(IP, True)

        original = fake.apply_configuration

        async def broken(ip, port, config):
            raise DeviceProtocolError(f"{ip}:{port}", "INTERNAL: transient error")

        monkeypatch.setattr(fake, "apply_configuration", broken)
        with caplog.at_level(logging.WARNING):
            failed = await service.reconcile(device.id)
        assert failed is not None and not failed.delivered
        assert failed.device.sync_status == SyncStatus.OUT_OF_SYNC
        assert "INTERNAL" in caplog.text

        monkeypatch.setattr(fake, "apply_configuration", original)
        healed = await service.reconcile(device.id)
        assert healed is not None and healed.delivered is True
        assert healed.device.sync_status == SyncStatus.SYNCED
        assert fake.device(IP).config.ssid == "Proto-Recovery"
    finally:
        session.close()


async def test_concurrent_reconciles_push_only_once(svc_env):
    make_service, fake = svc_env
    device = await _onboard(make_service)

    s1, sess1 = make_service()
    s2, sess2 = make_service()
    try:
        fake.set_reachable(IP, False)
        await s1.update_config(device.id, {"ssid": "Once-Only"})
        fake.set_reachable(IP, True)

        original = fake.apply_configuration

        async def slow_apply(ip, port, config):
            await asyncio.sleep(0.05)
            return await original(ip, port, config)

        fake.apply_configuration = slow_apply
        r1, r2 = await asyncio.gather(s1.reconcile(device.id), s2.reconcile(device.id))

        pushed = [r for r in (r1, r2) if r is not None]
        skipped = [r for r in (r1, r2) if r is None]
        assert len(pushed) == 1 and len(skipped) == 1
        assert pushed[0].delivered is True
        assert pushed[0].device.sync_status == SyncStatus.SYNCED
        assert len(fake.device(IP).applied_log) == 1
    finally:
        sess1.close()
        sess2.close()


async def test_reconcile_missing_or_deleted_device_returns_none(svc_env):
    make_service, fake = svc_env
    device = await _onboard(make_service)

    s1, sess1 = make_service()
    s2, sess2 = make_service()
    try:
        assert await s1.reconcile(9999) is None

        fake.set_reachable(IP, False)
        await s1.update_config(device.id, {"ssid": "Delete-Race"})
        fake.set_reachable(IP, True)

        original = fake.apply_configuration

        async def slow_apply(ip, port, config):
            await asyncio.sleep(0.05)
            return await original(ip, port, config)

        fake.apply_configuration = slow_apply

        async def delete_soon():
            await asyncio.sleep(0.01)
            s2.delete_device(device.id)

        rec, _ = await asyncio.gather(s1.reconcile(device.id), delete_soon())
        assert rec is None
    finally:
        sess1.close()
        sess2.close()
