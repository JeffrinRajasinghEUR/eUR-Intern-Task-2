import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import (Device, DeviceConfiguration, DeviceStatusHistory,
                        HealthStatus, SyncStatus)


def make_device(device_id="AP-001", ip="172.28.0.11") -> Device:
    return Device(device_id=device_id, management_ip=ip, grpc_port=50051)


def test_defaults(db):
    d = make_device()
    db.add(d)
    db.commit()
    assert d.health_status == HealthStatus.UNKNOWN
    assert d.sync_status == SyncStatus.SYNCED
    assert d.consecutive_failures == 0
    assert d.created_at is not None


def test_duplicate_ip_rejected(db):
    db.add(make_device("AP-001", "172.28.0.11"))
    db.commit()
    db.add(make_device("AP-002", "172.28.0.11"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_duplicate_device_id_rejected(db):
    db.add(make_device("AP-001", "172.28.0.11"))
    db.commit()
    db.add(make_device("AP-001", "172.28.0.12"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_delete_cascades_to_config_and_history(db):
    d = make_device()
    d.configuration = DeviceConfiguration(desired_ssid="Corp", desired_vlan_id=10)
    d.history.append(
        DeviceStatusHistory(previous_status=None, current_status=HealthStatus.ONLINE)
    )
    db.add(d)
    db.commit()
    db.delete(d)
    db.commit()
    assert db.scalars(select(DeviceConfiguration)).all() == []
    assert db.scalars(select(DeviceStatusHistory)).all() == []


def test_config_version_starts_at_zero(db):
    d = make_device()
    d.configuration = DeviceConfiguration()
    db.add(d)
    db.commit()
    assert d.configuration.config_version == 0
