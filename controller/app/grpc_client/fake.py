"""In-memory fake devices, for development and tests before real gRPC exists.

Behaves like the real thing where it matters: unknown IPs are unreachable, the
device keeps its own applied version, re-sending a version it already has is a
harmless no-op, and tests can simulate outages and rejected pushes.
"""
from dataclasses import dataclass, field, replace
from typing import Iterable

from app.grpc_client.base import ApplyResult, DeviceConfig, DeviceInfo, EchoResult
from app.grpc_client.errors import DeviceUnreachableError


@dataclass
class _FakeDevice:
    device_id: str
    config: DeviceConfig
    reachable: bool = True
    reject_next: str | None = None
    model: str = "SimAP-100"
    firmware_version: str = "1.0.0"
    applied_log: list[DeviceConfig] = field(default_factory=list)


class FakeDeviceClient:
    def __init__(self, reachable_ips: Iterable[str] = ()) -> None:
        self._devices: dict[str, _FakeDevice] = {}
        for index, ip in enumerate(reachable_ips, start=1):
            self.add_device(ip, f"AP-{index:03d}")

    # ---- test / simulation controls -------------------------------------
    def add_device(self, ip: str, device_id: str) -> None:
        self._devices[ip] = _FakeDevice(
            device_id=device_id,
            config=DeviceConfig(
                version=0,
                device_name=device_id,
                mac_address=f"02:00:00:00:00:{len(self._devices) + 1:02x}",
                ssid="Default-SSID",
                vlan_id=1,
                device_type="access-point",
            ),
        )

    def set_reachable(self, ip: str, reachable: bool) -> None:
        self._devices[ip].reachable = reachable

    def reject_next_apply(self, ip: str, message: str = "rejected by device") -> None:
        self._devices[ip].reject_next = message

    def device(self, ip: str) -> _FakeDevice:
        return self._devices[ip]

    # ---- DeviceClient interface ------------------------------------------
    def _get(self, ip: str, port: int) -> _FakeDevice:
        dev = self._devices.get(ip)
        if dev is None:
            raise DeviceUnreachableError(f"{ip}:{port}", "connection timed out")
        if not dev.reachable:
            raise DeviceUnreachableError(f"{ip}:{port}", "connection refused")
        return dev

    async def get_device_info(self, ip: str, port: int) -> DeviceInfo:
        dev = self._get(ip, port)
        return DeviceInfo(dev.device_id, dev.model, dev.firmware_version, dev.config)

    async def apply_configuration(self, ip: str, port: int, config: DeviceConfig) -> ApplyResult:
        dev = self._get(ip, port)
        if dev.reject_next is not None:
            message, dev.reject_next = dev.reject_next, None
            return ApplyResult(False, dev.config.version, message)
        if config.version > dev.config.version:
            dev.config = replace(config)
            dev.applied_log.append(dev.config)
            return ApplyResult(True, dev.config.version, "applied")
        if config.version == dev.config.version:
            return ApplyResult(True, dev.config.version, "already applied")
        return ApplyResult(False, dev.config.version, f"stale version {config.version} < {dev.config.version}")

    async def get_configuration(self, ip: str, port: int) -> DeviceConfig:
        return self._get(ip, port).config

    async def echo(self, ip: str, port: int) -> EchoResult:
        dev = self._get(ip, port)
        return EchoResult(dev.device_id, dev.config.version)
