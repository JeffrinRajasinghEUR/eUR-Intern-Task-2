"""Health-status transition rule, shared by onboarding (now) and monitoring (Day 8)."""
from app.models import Device, HealthStatus
from app.repositories.device_repository import DeviceRepository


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
