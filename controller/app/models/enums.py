"""Fixed vocabularies shared by models, services and API schemas."""
import enum


class HealthStatus(str, enum.Enum):
    UNKNOWN = "UNKNOWN"   # registered, not yet echoed
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"


class SyncStatus(str, enum.Enum):
    SYNCED = "SYNCED"                        # device applied the desired version
    OUT_OF_SYNC = "OUT_OF_SYNC"              # push failed or desired > applied
    DEVICE_UNREACHABLE = "DEVICE_UNREACHABLE"  # could not contact the device
