"""Request and response schemas (Pydantic). This is where validation lives."""
import ipaddress
import re
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (AfterValidator, BaseModel, ConfigDict, Field, StrictInt,
                      StringConstraints, model_validator)

from app.models import Device, DeviceConfiguration, HealthStatus, SyncStatus

DeviceType = Literal["access-point", "switch", "router", "gateway"]
IMMUTABLE_FIELDS = ("management_ip", "device_id")

_MAC_RE = re.compile(r"^[0-9a-f]{2}([:-])(?:[0-9a-f]{2}\1){4}[0-9a-f]{2}$", re.IGNORECASE)


def _normalise_mac(value: str) -> str:
    if not _MAC_RE.match(value.strip()):
        raise ValueError("must look like aa:bb:cc:dd:ee:ff")
    return value.strip().lower().replace("-", ":")


def _validate_ipv4(value: str) -> str:
    try:
        ip = ipaddress.IPv4Address(value.strip())
    except ValueError:
        raise ValueError("must be a valid IPv4 address, e.g. 172.28.0.11") from None
    if ip.is_unspecified or ip.is_loopback or ip.is_multicast or ip == ipaddress.IPv4Address("255.255.255.255"):
        raise ValueError("must be a usable unicast address (not 0.0.0.0, loopback, multicast or broadcast)")
    return str(ip)


MacAddress = Annotated[str, AfterValidator(_normalise_mac)]
IPv4 = Annotated[str, AfterValidator(_validate_ipv4)]
Ssid = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
DeviceName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Location = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
VlanId = Annotated[StrictInt, Field(ge=1, le=4094)]
Port = Annotated[StrictInt, Field(ge=1, le=65535)]


class _EditableConfigBase(BaseModel):
    """Shared behaviour of the two update bodies (partial updates)."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _reject_immutable(cls, data: Any) -> Any:
        if isinstance(data, dict):
            for name in IMMUTABLE_FIELDS:
                if name in data:
                    raise ValueError(f"{name} is immutable and cannot be changed after onboarding")
        return data

    @model_validator(mode="after")
    def _require_a_change(self) -> "_EditableConfigBase":
        if not self.model_fields_set:
            raise ValueError("provide at least one field to update")
        return self

    def changes(self) -> dict[str, Any]:
        """Fields the client supplied. Omitted = unchanged; explicit null = clear."""
        return {name: getattr(self, name) for name in self.model_fields_set}


class ConfigUpdate(_EditableConfigBase):
    """PUT /api/devices/{id}/config: any of the six editable fields."""

    device_name: DeviceName | None = None
    mac_address: MacAddress | None = None
    ssid: Ssid | None = None
    vlan_id: VlanId | None = None
    location: Location | None = None
    device_type: DeviceType | None = None


class DeviceUpdate(_EditableConfigBase):
    """PUT /api/devices/{id}: the descriptive fields only."""

    device_name: DeviceName | None = None
    location: Location | None = None
    device_type: DeviceType | None = None


class DeviceCreate(BaseModel):
    """POST /api/devices: the identity comes from the device, not the client."""

    model_config = ConfigDict(extra="forbid")

    management_ip: IPv4
    grpc_port: Port | None = None


# ---------------------------------------------------------------- responses
class ConfigValues(BaseModel):
    device_name: str | None = None
    mac_address: str | None = None
    ssid: str | None = None
    vlan_id: int | None = None
    location: str | None = None
    device_type: str | None = None

    @classmethod
    def from_orm_config(cls, cfg: DeviceConfiguration) -> "ConfigValues":
        return cls(
            device_name=cfg.desired_device_name,
            mac_address=cfg.desired_mac_address,
            ssid=cfg.desired_ssid,
            vlan_id=cfg.desired_vlan_id,
            location=cfg.desired_location,
            device_type=cfg.desired_device_type,
        )


class DeviceOut(BaseModel):
    id: int
    device_id: str
    management_ip: str
    grpc_port: int
    model: str | None
    firmware_version: str | None
    health_status: HealthStatus
    sync_status: SyncStatus
    desired_config_version: int
    applied_config_version: int
    last_seen: datetime | None
    created_at: datetime
    updated_at: datetime
    configuration: ConfigValues

    @classmethod
    def from_device(cls, d: Device) -> "DeviceOut":
        return cls(
            id=d.id,
            device_id=d.device_id,
            management_ip=d.management_ip,
            grpc_port=d.grpc_port,
            model=d.model,
            firmware_version=d.firmware_version,
            health_status=d.health_status,
            sync_status=d.sync_status,
            desired_config_version=d.configuration.config_version,
            applied_config_version=d.applied_config_version,
            last_seen=d.last_seen,
            created_at=d.created_at,
            updated_at=d.updated_at,
            configuration=ConfigValues.from_orm_config(d.configuration),
        )


class LiveConfigOut(ConfigValues):
    """The configuration the device itself reports as applied."""

    version: int


class ConfigOut(BaseModel):
    id: int
    desired: ConfigValues
    desired_version: int
    applied_version: int  # controller's record of the last version the device acknowledged
    sync_status: SyncStatus
    device_reachable: bool
    live: LiveConfigOut | None  # fetched from the device right now, null if unreachable


class ConfigUpdateOut(BaseModel):
    id: int
    desired: ConfigValues
    desired_version: int
    applied_version: int
    sync_status: SyncStatus
    delivered: bool
    message: str


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    previous_status: HealthStatus | None
    current_status: HealthStatus
    timestamp: datetime
    details: str | None


class SummaryOut(BaseModel):
    total: int
    online: int
    offline: int
    unknown: int
    synced: int
    out_of_sync: int
    device_unreachable: int
