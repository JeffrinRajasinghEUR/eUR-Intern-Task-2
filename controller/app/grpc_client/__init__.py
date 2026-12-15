"""Device communication layer: interface, fake client, and (Day 5) gRPC client."""
from functools import lru_cache

from app.core.config import get_settings
from app.grpc_client.base import DeviceClient


@lru_cache
def get_device_client() -> DeviceClient:
    """Pick the client implementation from settings (DEVICE_CLIENT=fake|grpc)."""
    settings = get_settings()
    if settings.device_client == "fake":
        from app.grpc_client.fake import FakeDeviceClient

        return FakeDeviceClient(settings.fake_device_ip_list)
    raise NotImplementedError("The real gRPC client is implemented on Day 5")
