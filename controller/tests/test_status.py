"""Health-status transition rule: history only on change."""
from app.models import Device, HealthStatus
from app.repositories.device_repository import DeviceRepository
from app.services.status import apply_health_status


def _device(db) -> tuple[DeviceRepository, Device]:
    repo = DeviceRepository(db)
    d = Device(device_id="AP-001", management_ip="172.28.0.11", grpc_port=50051,
               health_status=HealthStatus.UNKNOWN)
    repo.add(d)
    return repo, d


def test_transition_records_history(db):
    repo, d = _device(db)
    assert apply_health_status(repo, d, HealthStatus.ONLINE, "first echo") is True
    assert d.health_status == HealthStatus.ONLINE
    rows = repo.history(d.id, 10, 0)
    assert [(r.previous_status, r.current_status) for r in rows] == [
        (HealthStatus.UNKNOWN, HealthStatus.ONLINE)]


def test_same_status_creates_no_history(db):
    repo, d = _device(db)
    apply_health_status(repo, d, HealthStatus.ONLINE)
    assert apply_health_status(repo, d, HealthStatus.ONLINE) is False
    assert len(repo.history(d.id, 10, 0)) == 1


def test_full_cycle_is_recorded_newest_first(db):
    repo, d = _device(db)
    for status in (HealthStatus.ONLINE, HealthStatus.OFFLINE, HealthStatus.ONLINE):
        apply_health_status(repo, d, status)
    rows = repo.history(d.id, 10, 0)
    assert [r.current_status for r in rows] == [
        HealthStatus.ONLINE, HealthStatus.OFFLINE, HealthStatus.ONLINE]
