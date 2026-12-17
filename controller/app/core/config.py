"""Central application settings, read from environment variables.

Every tunable value lives here, so nothing is hardcoded elsewhere. Docker
Compose sets these through `environment:`; locally they fall back to defaults
(or a .env file).
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Web server
    controller_port: int = 8000
    log_level: str = "INFO"

    # Database (SQLite file; in Docker this path sits on a named volume)
    controller_db_path: str = "./data/controller.db"

    # Device communication: "grpc" (real devices) or "fake" (in-memory, for dev/tests)
    device_client: str = "grpc"
    fake_device_ips: str = "172.28.0.11,172.28.0.12,172.28.0.13,172.28.0.14,172.28.0.15"

    # gRPC towards devices
    device_grpc_port: int = 50051
    grpc_connect_timeout_seconds: float = 5.0   # deadline for info/apply/get RPCs

    # Health monitoring
    echo_interval_seconds: float = 60.0
    echo_timeout_seconds: float = 5.0
    offline_after_failures: int = 2


    @property
    def fake_device_ip_list(self) -> list[str]:
        return [ip.strip() for ip in self.fake_device_ips.split(",") if ip.strip()]


@lru_cache
def get_settings() -> Settings:
    """Create Settings once and reuse it (cheap to call from anywhere)."""
    return Settings()
