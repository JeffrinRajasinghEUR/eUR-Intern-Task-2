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


# ---- database-level integrity (second line of defence) ----------------------
from datetime import datetime, timezone  # noqa: E402

from sqlalchemy import text  # noqa: E402


def test_reported_device_info_columns(db):
    d = make_device()
    d.model, d.firmware_version = "SimAP-100", "1.0.0"
    db.add(d)
    db.commit()
    assert (d.model, d.firmware_version) == ("SimAP-100", "1.0.0")


def test_timestamps_roundtrip_as_utc_aware(db):
    d = make_device()
    d.last_seen = datetime(2026, 12, 15, 10, 30, tzinfo=timezone.utc)
    db.add(d)
    db.commit()
    db.expire_all()
    loaded = db.get(Device, d.id)
    assert loaded.last_seen.tzinfo is not None
    assert loaded.last_seen.utcoffset().total_seconds() == 0
    assert loaded.created_at.isoformat().endswith("+00:00")


def test_naive_datetime_is_rejected(db):
    d = make_device()
    d.last_seen = datetime(2026, 12, 15, 10, 30)  # no tzinfo
    db.add(d)
    with pytest.raises(Exception):
        db.commit()


def test_database_rejects_invalid_enum_value(db):
    with pytest.raises(IntegrityError):
        db.execute(text(
            "INSERT INTO devices (device_id, management_ip, grpc_port, health_status,"
            " sync_status, consecutive_failures, applied_config_version, created_at,"
            " updated_at) VALUES ('X','1.1.1.1',50051,'ONLNE','SYNCED',0,0,'t','t')"
        ))


def test_database_blocks_management_ip_change(db):
    d = make_device()
    db.add(d)
    db.commit()
    d.management_ip = "172.28.0.99"
    with pytest.raises(IntegrityError, match="immutable"):
        db.commit()


def test_management_ip_same_value_update_allowed(db):
    d = make_device()
    db.add(d)
    db.commit()
    d.management_ip = d.management_ip
    d.health_status = HealthStatus.ONLINE
    db.commit()  # unrelated update still works


@pytest.mark.parametrize("vlan", [0, 4095, -5])
def test_database_rejects_out_of_range_vlan(db, vlan):
    d = make_device()
    d.configuration = DeviceConfiguration(desired_vlan_id=vlan)
    db.add(d)
    with pytest.raises(IntegrityError):
        db.commit()


def test_database_rejects_negative_failure_counter(db):
    d = make_device()
    d.consecutive_failures = -1
    db.add(d)
    with pytest.raises(IntegrityError):
        db.commit()
