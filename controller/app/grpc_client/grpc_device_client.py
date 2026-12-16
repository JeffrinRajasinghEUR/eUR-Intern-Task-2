"""Real gRPC client: the controller's side of proto/device.proto.

Design notes
- grpc.aio: calls are awaited, so many devices can be contacted concurrently
  without blocking the FastAPI event loop.
- One short-lived channel per call. With only a handful of devices this costs
  almost nothing, and it avoids a long-lived channel sitting in gRPC's
  reconnect back-off after a device restart (which would delay noticing that
  the device is back).
- Every RPC has a deadline. A stopped container drops packets, so without a
  deadline a call could wait forever.
- gRPC errors are translated into our own exceptions so the services never
  see grpc types: UNAVAILABLE / DEADLINE_EXCEEDED -> DeviceUnreachableError,
  anything else -> DeviceProtocolError.
"""
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, Awaitable, Callable, TypeVar

import grpc

from app.generated import device_pb2 as pb
from app.generated import device_pb2_grpc as pb_grpc
from app.grpc_client.base import ApplyResult, DeviceConfig, DeviceInfo, EchoResult
from app.grpc_client.errors import DeviceProtocolError, DeviceUnreachableError

logger = logging.getLogger(__name__)
T = TypeVar("T")

_CONFIG_FIELDS = ("device_name", "mac_address", "ssid", "vlan_id", "location", "device_type")
_SUCCESS = (pb.APPLIED, pb.ALREADY_APPLIED)


def to_proto_config(config: DeviceConfig) -> pb.DeviceConfig:
    msg = pb.DeviceConfig()
    for name in _CONFIG_FIELDS:
        value = getattr(config, name)
        if value is not None:               # unset field == absent == cleared on the device
            setattr(msg, name, value)
    return msg


def from_proto_config(version: int, msg: pb.DeviceConfig) -> DeviceConfig:
    return DeviceConfig(
        version=version,
        **{n: (getattr(msg, n) if msg.HasField(n) else None) for n in _CONFIG_FIELDS},
    )


class GrpcDeviceClient:
    def __init__(self, request_timeout: float, echo_timeout: float) -> None:
        self.request_timeout = request_timeout
        self.echo_timeout = echo_timeout

    @asynccontextmanager
    async def _stub(self, address: str) -> AsyncIterator[pb_grpc.DeviceServiceStub]:
        async with grpc.aio.insecure_channel(address) as channel:
            yield pb_grpc.DeviceServiceStub(channel)

    async def _call(
        self,
        ip: str,
        port: int,
        rpc: str,
        timeout: float,
        invoke: Callable[[pb_grpc.DeviceServiceStub, float], Awaitable[T]],
    ) -> T:
        address = f"{ip}:{port}"
        try:
            async with self._stub(address) as stub:
                return await invoke(stub, timeout)
        except grpc.aio.AioRpcError as exc:
            code = exc.code()
            logger.debug("gRPC %s to %s failed: %s", rpc, address, code.name)
            if code == grpc.StatusCode.DEADLINE_EXCEEDED:
                raise DeviceUnreachableError(address, f"no response within {timeout:g}s") from exc
            if code == grpc.StatusCode.UNAVAILABLE:
                raise DeviceUnreachableError(address, "connection refused or device is down") from exc
            raise DeviceProtocolError(address, f"{code.name}: {exc.details()}") from exc

    # ---- DeviceClient interface ------------------------------------------------
    async def get_device_info(self, ip: str, port: int) -> DeviceInfo:
        reply = await self._call(
            ip, port, "GetDeviceInfo", self.request_timeout,
            lambda stub, t: stub.GetDeviceInfo(pb.GetDeviceInfoRequest(), timeout=t),
        )
        return DeviceInfo(
            device_id=reply.device_id,
            model=reply.model or None,
            firmware_version=reply.firmware_version or None,
            config=from_proto_config(reply.config_version, reply.config),
        )

    async def apply_configuration(self, ip: str, port: int, config: DeviceConfig) -> ApplyResult:
        request = pb.ApplyConfigurationRequest(
            config_version=config.version, config=to_proto_config(config)
        )
        reply = await self._call(
            ip, port, "ApplyConfiguration", self.request_timeout,
            lambda stub, t: stub.ApplyConfiguration(request, timeout=t),
        )
        return ApplyResult(
            success=reply.status in _SUCCESS,
            applied_version=reply.applied_version,
            message=reply.message or pb.AckStatus.Name(reply.status),
        )

    async def get_configuration(self, ip: str, port: int) -> DeviceConfig:
        reply = await self._call(
            ip, port, "GetConfiguration", self.request_timeout,
            lambda stub, t: stub.GetConfiguration(pb.GetConfigurationRequest(), timeout=t),
        )
        return from_proto_config(reply.config_version, reply.config)

    async def echo(self, ip: str, port: int) -> EchoResult:
        reply = await self._call(
            ip, port, "Echo", self.echo_timeout,
            lambda stub, t: stub.Echo(pb.EchoRequest(message="controller-echo"), timeout=t),
        )
        return EchoResult(device_id=reply.device_id, config_version=reply.config_version)
