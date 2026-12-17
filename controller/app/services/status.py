"""Health-status transition rules, shared by onboarding and monitoring."""
from dataclasses import dataclass

from app.models import Device, HealthStatus
from app.repositories.device_repository import DeviceRepository


@dataclass(frozen=True)
class HealthTransition:
    """Result of evaluating one Echo outcome against the current health state."""

    health_status: HealthStatus
    consecutive_failures: int
    changed: bool
    details: str | None = None


def evaluate_echo_outcome(
    current_status: HealthStatus,
    consecutive_failures: int,
    *,
    succeeded: bool,
    offline_after: int,
    failure_reason: str | None = None,
) -> HealthTransition:
    """Pure state-machine rule for Echo successes and consecutive failures.

    A single failure keeps the current status; reaching `offline_after` consecutive
    failures transitions to OFFLINE. Any success resets failures to 0 and restores ONLINE.
    """
    threshold = max(1, offline_after)
    if succeeded:
        changed = current_status != HealthStatus.ONLINE
        details = None
        if changed:
            details = "echo succeeded after outage" if current_status == HealthStatus.OFFLINE else "device responded to echo"
        return HealthTransition(
            health_status=HealthStatus.ONLINE,
            consecutive_failures=0,
            changed=changed,
            details=details,
        )

    failures = consecutive_failures + 1
    if failures >= threshold:
        changed = current_status != HealthStatus.OFFLINE
        details = None
        if changed:
            details = (
                f"missed {failures} consecutive echo checks ({failure_reason})"
                if failure_reason
                else f"missed {failures} consecutive echo checks"
            )
        return HealthTransition(
            health_status=HealthStatus.OFFLINE,
            consecutive_failures=failures,
            changed=changed,
            details=details,
        )

    return HealthTransition(
        health_status=current_status,
        consecutive_failures=failures,
        changed=False,
        details=None,
    )


def apply_health_status(
    repo: DeviceRepository,
    device: Device,
    new_status: HealthStatus,
    details: str | None = None,
) -> bool:
    """Set the device's health; record a history row ONLY if the status changed.

    Returns True when a transition happened.
    """
    if device.health_status == new_status:
        return False
    previous = device.health_status
    device.health_status = new_status
    repo.add_history(device.id, previous, new_status, details)
    return True
