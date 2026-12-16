"""Device communication layer: interface, fake client, and the real gRPC client."""
from functools import lru_cache

from app.core.config import get_settings
from app.grpc_client.base import DeviceClient


@lru_cache
def get_device_client() -> DeviceClient:
    """Pick the client from settings: DEVICE_CLIENT=grpc (default) or fake."""
    settings = get_settings()
    if settings.device_client == "fake":
        from app.grpc_client.fake import FakeDeviceClient

        return FakeDeviceClient(settings.fake_device_ip_list)
    if settings.device_client == "grpc":
        from app.grpc_client.grpc_device_client import GrpcDeviceClient

        return GrpcDeviceClient(
            request_timeout=settings.grpc_connect_timeout_seconds,
            echo_timeout=settings.echo_timeout_seconds,
        )
    raise ValueError(f"Unknown DEVICE_CLIENT {settings.device_client!r} (use 'grpc' or 'fake')")
