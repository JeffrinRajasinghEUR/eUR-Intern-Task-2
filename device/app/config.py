"""Device settings, read from environment variables (no hardcoded values)."""
import os
import re
from dataclasses import dataclass


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    device_id: str
    db_path: str = "/data/device.db"
    grpc_port: int = 50051
    log_level: str = "INFO"
    model: str = "SimAP-100"
    firmware_version: str = "1.0.0"
    mac_address: str | None = None   # optional override; default is derived from device_id
    max_workers: int = 8

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        env = dict(os.environ) if env is None else env
        device_id = env.get("DEVICE_ID", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", device_id):
            raise ConfigError("DEVICE_ID is required (1-64 chars: letters, digits, '-', '_')")
        return cls(
            device_id=device_id,
            db_path=env.get("DEVICE_DB_PATH", cls.db_path),
            grpc_port=int(env.get("DEVICE_GRPC_PORT", cls.grpc_port)),
            log_level=env.get("LOG_LEVEL", cls.log_level),
            model=env.get("DEVICE_MODEL", cls.model),
            firmware_version=env.get("DEVICE_FIRMWARE", cls.firmware_version),
            mac_address=env.get("DEVICE_MAC") or None,
            max_workers=int(env.get("GRPC_MAX_WORKERS", cls.max_workers)),
        )
