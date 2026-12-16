"""GrpcDeviceClient against a scripted stand-in server (message mapping, timeouts, errors)."""
import asyncio
from concurrent import futures

import grpc
import pytest

from app.generated import device_pb2 as pb
from app.generated import device_pb2_grpc as pb_grpc
from app.grpc_client.base import DeviceConfig
from app.grpc_client.errors import DeviceProtocolError, DeviceUnreachableError
from app.grpc_client.grpc_device_client import GrpcDeviceClient

pytestmark = pytest.mark.asyncio


class ScriptedDevice(pb_grpc.DeviceServiceServicer):
    """A device whose replies tests can script."""

    def __init__(self) -> None:
        self.delay = 0.0
        self.abort_with: grpc.StatusCode | None = None
        self.ack_status = pb.APPLIED
        self.applied_version = 1
        self.last_apply: pb.ApplyConfigurationRequest | None = None

    def _maybe_fail(self, context):
        import time
        if self.delay:
            time.sleep(self.delay)
        if self.abort_with:
            context.abort(self.abort_with, "scripted failure")

    def GetDeviceInfo(self, request, context):  # noqa: N802
        self._maybe_fail(context)
        return pb.GetDeviceInfoResponse(
            device_id="AP-007", model="SimAP-100", firmware_version="1.0.0", config_version=3,
            config=pb.DeviceConfig(ssid="Corp", vlan_id=10),        # name/mac/location/type unset
        )

    def ApplyConfiguration(self, request, context):  # noqa: N802
        self._maybe_fail(context)
        self.last_apply = request
        return pb.ApplyConfigurationResponse(
            status=self.ack_status, applied_version=self.applied_version, message="scripted")

    def GetConfiguration(self, request, context):  # noqa: N802
        self._maybe_fail(context)
        return pb.GetConfigurationResponse(config_version=5, config=pb.DeviceConfig(ssid="Live"))

    def Echo(self, request, context):  # noqa: N802
        self._maybe_fail(context)
        return pb.EchoResponse(message=request.message, device_id="AP-007", config_version=5)


@pytest.fixture
def device():
    servicer = ScriptedDevice()
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    pb_grpc.add_DeviceServiceServicer_to_server(servicer, server)
    port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    servicer.port = port
    yield servicer
    server.stop(grace=None).wait()


@pytest.fixture
def client() -> GrpcDeviceClient:
    return GrpcDeviceClient(request_timeout=1.0, echo_timeout=1.0)


async def test_get_device_info_maps_fields_and_absent_values_to_none(device, client):
    info = await client.get_device_info("127.0.0.1", device.port)
    assert (info.device_id, info.model, info.firmware_version) == ("AP-007", "SimAP-100", "1.0.0")
    assert info.config.version == 3
    assert (info.config.ssid, info.config.vlan_id) == ("Corp", 10)
    assert info.config.device_name is None and info.config.location is None   # absent -> None


async def test_apply_sends_version_and_omits_none_fields(device, client):
    cfg = DeviceConfig(version=4, ssid="Lab", vlan_id=20)          # location etc. are None
    result = await client.apply_configuration("127.0.0.1", device.port, cfg)
    sent = device.last_apply
    assert sent.config_version == 4
    assert sent.config.HasField("ssid") and sent.config.HasField("vlan_id")
    assert not sent.config.HasField("location")                    # None really means "cleared"
    assert result.success and result.applied_version == 1


@pytest.mark.parametrize("status,ok", [
    (pb.APPLIED, True), (pb.ALREADY_APPLIED, True),
    (pb.STALE_VERSION, False), (pb.INVALID_CONFIG, False),
])
async def test_ack_status_maps_to_success_flag(device, client, status, ok):
    device.ack_status = status
    result = await client.apply_configuration("127.0.0.1", device.port, DeviceConfig(version=1))
    assert result.success is ok


async def test_get_configuration_and_echo(device, client):
    cfg = await client.get_configuration("127.0.0.1", device.port)
    assert (cfg.version, cfg.ssid) == (5, "Live")
    echo = await client.echo("127.0.0.1", device.port)
    assert (echo.device_id, echo.config_version) == ("AP-007", 5)


async def test_nothing_listening_is_unreachable_and_fast(client):
    started = asyncio.get_event_loop().time()
    with pytest.raises(DeviceUnreachableError) as err:
        await client.echo("127.0.0.1", 1)
    assert asyncio.get_event_loop().time() - started < 3
    assert "127.0.0.1:1" in str(err.value)


async def test_slow_device_hits_deadline_and_is_unreachable(device):
    device.delay = 1.0
    fast = GrpcDeviceClient(request_timeout=0.2, echo_timeout=0.2)
    with pytest.raises(DeviceUnreachableError) as err:
        await fast.echo("127.0.0.1", device.port)
    assert "no response within" in err.value.reason


@pytest.mark.parametrize("code", [grpc.StatusCode.UNAVAILABLE])
async def test_unavailable_status_is_unreachable(device, client, code):
    device.abort_with = code
    with pytest.raises(DeviceUnreachableError):
        await client.get_device_info("127.0.0.1", device.port)


@pytest.mark.parametrize("code", [grpc.StatusCode.INTERNAL, grpc.StatusCode.UNIMPLEMENTED])
async def test_other_grpc_errors_are_protocol_errors_not_unreachable(device, client, code):
    device.abort_with = code
    with pytest.raises(DeviceProtocolError) as err:
        await client.get_device_info("127.0.0.1", device.port)
    assert code.name in err.value.reason


async def test_many_devices_are_contacted_concurrently(device, client):
    device.delay = 0.3
    started = asyncio.get_event_loop().time()
    await asyncio.gather(*[client.echo("127.0.0.1", device.port) for _ in range(4)])
    assert asyncio.get_event_loop().time() - started < 1.0         # not 4 x 0.3 s in series
