"""The controller's view of a device: plain data classes plus a Protocol.

The service layer only knows this interface. The fake client implements it now;
the real gRPC client (Day 5) will implement the same four methods, which mirror
the RPCs in proto/device.proto: GetDeviceInfo, ApplyConfiguration,
GetConfiguration and Echo.
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DeviceConfig:
    """A configuration plus its version (used for both pushing and reading)."""

    version: int
    device_name: str | None = None
    mac_address: str | None = None
    ssid: str | None = None
    vlan_id: int | None = None
    location: str | None = None
    device_type: str | None = None


@dataclass(frozen=True)
class DeviceInfo:
    device_id: str
    model: str | None
    firmware_version: str | None
    config: DeviceConfig  # what the device currently has applied


@dataclass(frozen=True)
class ApplyResult:
    success: bool
    applied_version: int  # the version the device actually holds afterwards
    message: str = ""


@dataclass(frozen=True)
class EchoResult:
    device_id: str
    config_version: int


class DeviceClient(Protocol):
    async def get_device_info(self, ip: str, port: int) -> DeviceInfo: ...

    async def apply_configuration(self, ip: str, port: int, config: DeviceConfig) -> ApplyResult: ...

    async def get_configuration(self, ip: str, port: int) -> DeviceConfig: ...

    async def echo(self, ip: str, port: int) -> EchoResult: ...
