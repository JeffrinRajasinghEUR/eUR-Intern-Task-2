"""Health-status transition rule: history only on change."""
from app.models import Device, HealthStatus
from app.repositories.device_repository import DeviceRepository
from app.services.status import apply_health_status, evaluate_echo_outcome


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


def test_evaluate_echo_outcome_requires_consecutive_failures_for_offline():
    first_fail = evaluate_echo_outcome(
        HealthStatus.ONLINE, 0, succeeded=False, offline_after=2, failure_reason="timed out"
    )
    assert (first_fail.health_status, first_fail.consecutive_failures, first_fail.changed) == (
        HealthStatus.ONLINE, 1, False
    )

    second_fail = evaluate_echo_outcome(
        first_fail.health_status,
        first_fail.consecutive_failures,
        succeeded=False,
        offline_after=2,
        failure_reason="timed out",
    )
    assert (second_fail.health_status, second_fail.consecutive_failures, second_fail.changed) == (
        HealthStatus.OFFLINE, 2, True
    )
    assert "2 consecutive" in (second_fail.details or "") and "timed out" in (second_fail.details or "")

    third_fail = evaluate_echo_outcome(
        second_fail.health_status, second_fail.consecutive_failures, succeeded=False, offline_after=2
    )
    assert (third_fail.health_status, third_fail.consecutive_failures, third_fail.changed) == (
        HealthStatus.OFFLINE, 3, False
    )


def test_evaluate_echo_outcome_recovery_and_partial_reset():
    recovered = evaluate_echo_outcome(HealthStatus.OFFLINE, 4, succeeded=True, offline_after=2)
    assert (recovered.health_status, recovered.consecutive_failures, recovered.changed) == (
        HealthStatus.ONLINE, 0, True
    )

    reset_only = evaluate_echo_outcome(HealthStatus.ONLINE, 1, succeeded=True, offline_after=2)
    assert (reset_only.health_status, reset_only.consecutive_failures, reset_only.changed) == (
        HealthStatus.ONLINE, 0, False
    )

    from_unknown = evaluate_echo_outcome(HealthStatus.UNKNOWN, 0, succeeded=False, offline_after=2)
    assert (from_unknown.health_status, from_unknown.consecutive_failures, from_unknown.changed) == (
        HealthStatus.UNKNOWN, 1, False
    )
