"""Importing this package registers every model with Base.metadata."""
from app.models.device import Device, DeviceConfiguration, DeviceStatusHistory
from app.models.enums import HealthStatus, SyncStatus

__all__ = [
    "Device",
    "DeviceConfiguration",
    "DeviceStatusHistory",
    "HealthStatus",
    "SyncStatus",
]
