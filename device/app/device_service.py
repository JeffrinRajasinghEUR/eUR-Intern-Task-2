"""Device business logic: validation and the apply / read / echo operations.

Knows nothing about gRPC; grpc_server.py translates protobuf <-> these types.
The device validates on its own: it never trusts the controller blindly.
"""
import hashlib
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime

from app.config import Settings
from app.database import (ConfigFields, DeviceDatabase, Identity,
                          StoredConfig)

logger = logging.getLogger(__name__)

ALLOWED_DEVICE_TYPES = {"access-point", "switch", "router", "gateway"}
_MAC_RE = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")


def derive_mac(device_id: str) -> str:
    """Stable, locally-administered unicast MAC derived from the DEVICE_ID."""
    digest = hashlib.sha256(device_id.encode()).digest()
    return ":".join(f"{b:02x}" for b in (0x02, *digest[:5]))


def default_config(settings: Settings) -> ConfigFields:
    return ConfigFields(
        device_name=settings.device_id,
        mac_address=settings.mac_address or derive_mac(settings.device_id),
        ssid="Default-SSID",
        vlan_id=1,
        device_type="access-point",
    )


def validate(config: ConfigFields) -> list[str]:
    """Return a list of problems (empty list = valid)."""
    errors: list[str] = []
    if config.device_name is not None and not 1 <= len(config.device_name) <= 64:
        errors.append("device_name must be 1-64 characters")
    if config.mac_address is not None and not _MAC_RE.match(config.mac_address):
        errors.append("mac_address must look like aa:bb:cc:dd:ee:ff (lowercase)")
    if config.ssid is not None and not 1 <= len(config.ssid) <= 32:
        errors.append("ssid must be 1-32 characters")
    if config.vlan_id is not None and not 1 <= config.vlan_id <= 4094:
        errors.append("vlan_id must be between 1 and 4094")
    if config.location is not None and not 1 <= len(config.location) <= 128:
        errors.append("location must be 1-128 characters")
    if config.device_type is not None and config.device_type not in ALLOWED_DEVICE_TYPES:
        errors.append(f"device_type must be one of {sorted(ALLOWED_DEVICE_TYPES)}")
    return errors


@dataclass(frozen=True)
class ApplyOutcome:
    status: str            # APPLIED | ALREADY_APPLIED | STALE_VERSION | INVALID_CONFIG
    applied_version: int
    message: str


@dataclass(frozen=True)
class DeviceInfo:
    identity: Identity
    uptime_seconds: int
    config: StoredConfig


class DeviceService:
    def __init__(self, db: DeviceDatabase) -> None:
        self.db = db
        self._started = time.monotonic()

    def info(self) -> DeviceInfo:
        return DeviceInfo(
            self.db.get_identity(),
            int(time.monotonic() - self._started),
            self.db.get_config(),
        )

    def get_configuration(self) -> StoredConfig:
        return self.db.get_config()

    def echo(self) -> tuple[str, int]:
        return self.db.get_identity().device_id, self.db.get_config().version

    def apply_configuration(self, version: int, config: ConfigFields) -> ApplyOutcome:
        held = self.db.get_config().version
        if version < 0:
            return ApplyOutcome("INVALID_CONFIG", held, "config_version must not be negative")
        problems = validate(config)
        if problems:
            return ApplyOutcome("INVALID_CONFIG", held, "; ".join(problems))
        outcome, now_held = self.db.apply_if_newer(version, config)
        messages = {
            "APPLIED": f"configuration version {version} applied",
            "ALREADY_APPLIED": f"version {version} already applied (no change)",
            "STALE_VERSION": f"version {version} is older than applied version {now_held}",
        }
        return ApplyOutcome(outcome, now_held, messages[outcome])
