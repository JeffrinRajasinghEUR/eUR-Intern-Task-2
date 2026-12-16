"""Business logic for devices and configuration.

Pattern used in every use case:
  1. short database step (sync, run in a worker thread so the event loop is free)
  2. network step to the device (async, never holds a DB transaction open)
  3. short database step recording the outcome

The controller stores the DESIRED configuration; a push only becomes "applied"
when the device acknowledges the exact version.
"""
import logging
from dataclasses import dataclass
from typing import Any, Callable, TypeVar

from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.errors import (ConflictError, DeviceUnreachableAppError,
                             InvalidDeviceResponseError, NotFoundError)
from app.core.locks import device_lock
from app.grpc_client.base import DeviceClient, DeviceConfig, DeviceInfo
from app.grpc_client.errors import DeviceProtocolError, DeviceUnreachableError
from app.models import (Device, DeviceConfiguration, DeviceStatusHistory,
                        HealthStatus, SyncStatus)
from app.models.device import utcnow
from app.repositories.device_repository import DeviceRepository
from app.services.status import apply_health_status

logger = logging.getLogger(__name__)
T = TypeVar("T")

CONFIG_FIELDS = ("device_name", "mac_address", "ssid", "vlan_id", "location", "device_type")


def _to_device_config(cfg: DeviceConfiguration) -> DeviceConfig:
    return DeviceConfig(
        version=cfg.config_version,
        **{name: getattr(cfg, f"desired_{name}") for name in CONFIG_FIELDS},
    )


@dataclass
class ConfigUpdateResult:
    device: Device
    delivered: bool
    message: str


@dataclass
class ConfigView:
    device: Device
    live: DeviceConfig | None


@dataclass
class _Staged:
    """Snapshot taken inside the staging transaction (safe to use after it ends)."""

    changed: bool
    ip: str = ""
    port: int = 0
    payload: DeviceConfig | None = None


class DeviceService:
    def __init__(self, repo: DeviceRepository, client: DeviceClient, settings: Settings) -> None:
        self.repo = repo
        self.client = client
        self.settings = settings

    @staticmethod
    async def _db(fn: Callable[..., T], *args: Any) -> T:
        return await run_in_threadpool(fn, *args)

    # ================================================================ reads
    def list_devices(self, health=None, sync=None, search=None) -> list[Device]:
        return self.repo.find_all(health, sync, search)

    def get_device(self, pk: int) -> Device:
        device = self.repo.get(pk)
        if device is None:
            raise NotFoundError(f"Device {pk} not found")
        return device

    def get_history(self, pk: int, limit: int, offset: int) -> list[DeviceStatusHistory]:
        self.get_device(pk)  # 404 if missing
        return self.repo.history(pk, limit, offset)

    def get_summary(self) -> dict[str, int]:
        health = self.repo.count_by_health()
        sync = self.repo.count_by_sync()
        return {
            "total": sum(health.values()),
            "online": health.get(HealthStatus.ONLINE, 0),
            "offline": health.get(HealthStatus.OFFLINE, 0),
            "unknown": health.get(HealthStatus.UNKNOWN, 0),
            "synced": sync.get(SyncStatus.SYNCED, 0),
            "out_of_sync": sync.get(SyncStatus.OUT_OF_SYNC, 0),
            "device_unreachable": sync.get(SyncStatus.DEVICE_UNREACHABLE, 0),
        }

    def delete_device(self, pk: int) -> None:
        device = self.get_device(pk)
        self.repo.delete(device)
        self.repo.commit()
        logger.info("device removed", extra={"device_id": device.device_id})

    # ============================================================ onboarding
    async def onboard(self, ip: str, port: int | None) -> Device:
        port = port or self.settings.device_grpc_port
        await self._db(self._assert_ip_free, ip)  # cheap check before any network call
        try:
            info = await self.client.get_device_info(ip, port)
        except DeviceUnreachableError as exc:
            logger.warning("onboarding failed: unreachable", extra={"management_ip": ip})
            raise DeviceUnreachableAppError(
                f"Could not reach a device at {ip}:{port} ({exc.reason}). "
                "Check the IP address and that the device is running."
            ) from exc
        except DeviceProtocolError as exc:
            logger.warning("onboarding failed: device error", extra={"management_ip": ip})
            raise InvalidDeviceResponseError(f"Device at {ip}:{port} answered with an error: {exc.reason}") from exc
        return await self._db(self._register, ip, port, info)

    def _assert_ip_free(self, ip: str) -> None:
        existing = self.repo.get_by_ip(ip)
        if existing:
            raise ConflictError(f"A device with management IP {ip} is already registered ({existing.device_id})")

    def _register(self, ip: str, port: int, info: DeviceInfo) -> Device:
        if self.repo.get_by_device_id(info.device_id):
            raise ConflictError(f"Device {info.device_id} is already registered")
        cfg = info.config
        device = Device(
            device_id=info.device_id,
            management_ip=ip,
            grpc_port=port,
            model=info.model,
            firmware_version=info.firmware_version,
            health_status=HealthStatus.UNKNOWN,
            sync_status=SyncStatus.SYNCED,
            applied_config_version=cfg.version,
            last_seen=utcnow(),
        )
        # Adopt the configuration the device already has: desired == applied.
        device.configuration = DeviceConfiguration(
            config_version=cfg.version,
            **{f"desired_{name}": getattr(cfg, name) for name in CONFIG_FIELDS},
        )
        try:
            self.repo.add(device)
            apply_health_status(self.repo, device, HealthStatus.ONLINE, "onboarded")
            self.repo.commit()
        except IntegrityError as exc:
            self.repo.rollback()
            if self.repo.get_by_ip(ip) or self.repo.get_by_device_id(info.device_id):
                # lost a race with another onboarding request
                raise ConflictError(f"Device {info.device_id} or IP {ip} is already registered") from exc
            raise InvalidDeviceResponseError(
                f"Device {info.device_id} reported data the controller cannot store "
                f"(for example a VLAN outside 1-4094): {exc.orig}"
            ) from exc
        logger.info("device onboarded", extra={"device_id": device.device_id, "management_ip": ip})
        return device

    # ========================================================= configuration
    async def update_config(self, pk: int, changes: dict[str, Any]) -> ConfigUpdateResult:
        async with device_lock(pk):
            staged = await self._db(self._stage_change, pk, changes)
            if not staged.changed:
                device = await self._db(self.get_device, pk)
                return ConfigUpdateResult(
                    device, device.sync_status == SyncStatus.SYNCED, "No changes: values already match the desired configuration"
                )

            # Network step: no DB transaction is open here.
            outcome: SyncStatus
            applied_version: int | None = None
            try:
                ack = await self.client.apply_configuration(staged.ip, staged.port, staged.payload)
            except DeviceUnreachableError as exc:
                outcome, message = SyncStatus.DEVICE_UNREACHABLE, (
                    f"Saved as version {staged.payload.version}, but the device is unreachable "
                    f"({exc.reason}). It will be pushed when the device is back."
                )
            except DeviceProtocolError as exc:
                outcome, message = SyncStatus.OUT_OF_SYNC, (
                    f"Saved as version {staged.payload.version}, but the device returned an error: {exc.reason}"
                )
            else:
                applied_version = ack.applied_version
                if ack.success and ack.applied_version == staged.payload.version:
                    outcome, message = SyncStatus.SYNCED, f"Version {ack.applied_version} applied by the device"
                else:
                    outcome, message = SyncStatus.OUT_OF_SYNC, (
                        f"Saved as version {staged.payload.version}, but the device did not apply it: "
                        f"{ack.message or 'version mismatch'}"
                    )
            device = await self._db(self._record_push_outcome, pk, outcome, applied_version)
            logger.info(
                "configuration push finished",
                extra={"device_id": device.device_id, "status": outcome.value},
            )
            return ConfigUpdateResult(device, outcome == SyncStatus.SYNCED, message)

    def _stage_change(self, pk: int, changes: dict[str, Any]) -> _Staged:
        """Save the desired config + new version BEFORE contacting the device."""
        device = self.get_device(pk)
        cfg = device.configuration
        diff = {k: v for k, v in changes.items() if getattr(cfg, f"desired_{k}") != v}
        if not diff:
            return _Staged(changed=False)
        for name, value in diff.items():
            setattr(cfg, f"desired_{name}", value)
        cfg.config_version += 1
        device.sync_status = SyncStatus.OUT_OF_SYNC  # true until the device acknowledges
        self.repo.commit()
        return _Staged(True, device.management_ip, device.grpc_port, _to_device_config(cfg))

    def _record_push_outcome(self, pk: int, outcome: SyncStatus, applied_version: int | None) -> Device:
        device = self.repo.get(pk)
        if device is None:
            raise NotFoundError("The device was removed while its configuration was being applied")
        if applied_version is not None:
            device.applied_config_version = applied_version
        if outcome == SyncStatus.SYNCED:
            device.last_seen = utcnow()
        device.sync_status = outcome
        self.repo.commit()
        return device

    async def get_config_view(self, pk: int) -> ConfigView:
        device = await self._db(self.get_device, pk)
        ip, port = device.management_ip, device.grpc_port
        try:
            live = await self.client.get_configuration(ip, port)
        except (DeviceUnreachableError, DeviceProtocolError):
            live = None
        return ConfigView(device, live)
