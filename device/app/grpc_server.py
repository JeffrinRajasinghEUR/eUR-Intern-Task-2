"""gRPC server: translates protobuf messages <-> DeviceService calls.

No business logic lives here. Unexpected errors are logged and returned to the
caller as gRPC INTERNAL instead of crashing the server.
"""
import logging
from concurrent import futures
from datetime import timezone

import grpc
from google.protobuf.timestamp_pb2 import Timestamp

from app.database import ConfigFields, StoredConfig
from app.device_service import DeviceService
from app.generated import device_pb2 as pb
from app.generated import device_pb2_grpc as pb_grpc

logger = logging.getLogger(__name__)

_OPTIONAL_FIELDS = ("device_name", "mac_address", "ssid", "vlan_id", "location", "device_type")


def to_proto_config(fields: ConfigFields) -> pb.DeviceConfig:
    msg = pb.DeviceConfig()
    for name in _OPTIONAL_FIELDS:
        value = getattr(fields, name)
        if value is not None:          # absent field == "not set"
            setattr(msg, name, value)
    return msg


def from_proto_config(msg: pb.DeviceConfig) -> ConfigFields:
    return ConfigFields(**{n: (getattr(msg, n) if msg.HasField(n) else None) for n in _OPTIONAL_FIELDS})


def _timestamp(dt=None) -> Timestamp:
    ts = Timestamp()
    if dt is None:
        ts.GetCurrentTime()
    else:
        ts.FromDatetime(dt.astimezone(timezone.utc).replace(tzinfo=None))
    return ts


class DeviceServicer(pb_grpc.DeviceServiceServicer):
    def __init__(self, service: DeviceService) -> None:
        self.service = service

    def _guard(self, rpc: str, context: grpc.ServicerContext, fn):
        try:
            return fn()
        except Exception:  # noqa: BLE001 - last line of defence for a server
            logger.exception("unexpected error", extra={"rpc": rpc})
            context.abort(grpc.StatusCode.INTERNAL, "internal device error")

    def GetDeviceInfo(self, request, context):  # noqa: N802 (gRPC naming)
        def run():
            info = self.service.info()
            logger.info("GetDeviceInfo", extra={"rpc": "GetDeviceInfo", "peer": context.peer()})
            return pb.GetDeviceInfoResponse(
                device_id=info.identity.device_id,
                model=info.identity.model,
                firmware_version=info.identity.firmware_version,
                uptime_seconds=info.uptime_seconds,
                config_version=info.config.version,
                config=to_proto_config(info.config.fields),
            )
        return self._guard("GetDeviceInfo", context, run)

    def ApplyConfiguration(self, request, context):  # noqa: N802
        def run():
            outcome = self.service.apply_configuration(
                request.config_version, from_proto_config(request.config)
            )
            logger.info(
                outcome.message,
                extra={"rpc": "ApplyConfiguration", "status": outcome.status,
                       "config_version": outcome.applied_version, "peer": context.peer()},
            )
            return pb.ApplyConfigurationResponse(
                status=pb.AckStatus.Value(outcome.status),
                applied_version=outcome.applied_version,
                message=outcome.message,
            )
        return self._guard("ApplyConfiguration", context, run)

    def GetConfiguration(self, request, context):  # noqa: N802
        def run():
            stored: StoredConfig = self.service.get_configuration()
            logger.info("GetConfiguration", extra={"rpc": "GetConfiguration", "config_version": stored.version})
            return pb.GetConfigurationResponse(
                config_version=stored.version,
                config=to_proto_config(stored.fields),
                last_updated=_timestamp(stored.updated_at),
            )
        return self._guard("GetConfiguration", context, run)

    def Echo(self, request, context):  # noqa: N802
        def run():
            device_id, version = self.service.echo()
            # The container's own HEALTHCHECK echoes every few seconds: keep those quiet
            # so the logs show only real controller echoes.
            level = logging.DEBUG if request.message == "healthcheck" else logging.INFO
            logger.log(level, "Echo", extra={"rpc": "Echo", "config_version": version, "peer": context.peer()})
            return pb.EchoResponse(
                message=request.message,
                device_id=device_id,
                config_version=version,
                received_at=_timestamp(),
            )
        return self._guard("Echo", context, run)


def build_server(service: DeviceService, host: str, port: int, max_workers: int) -> tuple[grpc.Server, int]:
    """Create (not start) a server. Pass port=0 to let the OS pick one (tests)."""
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="grpc"))
    pb_grpc.add_DeviceServiceServicer_to_server(DeviceServicer(service), server)
    bound = server.add_insecure_port(f"{host}:{port}")
    if bound == 0:
        raise RuntimeError(f"could not bind gRPC server to {host}:{port}")
    return server, bound
