"""Integration tests: a real gRPC server on a local port, called over the wire."""
import concurrent.futures

import grpc
import pytest

from app.database import ConfigFields
from app.device_service import DeviceService
from app.generated import device_pb2 as pb
from app.generated import device_pb2_grpc as pb_grpc
from app.grpc_server import build_server
from tests.conftest import make_db


def apply(stub, version, **fields):
    return stub.ApplyConfiguration(
        pb.ApplyConfigurationRequest(config_version=version, config=pb.DeviceConfig(**fields)), timeout=5)


def test_get_device_info_returns_identity_and_current_config(grpc_stub, settings):
    info = grpc_stub.GetDeviceInfo(pb.GetDeviceInfoRequest(), timeout=5)
    assert info.device_id == "AP-001"
    assert info.model == settings.model and info.firmware_version == settings.firmware_version
    assert info.config_version == 0
    assert info.config.ssid == "Default-SSID" and info.config.vlan_id == 1
    assert info.uptime_seconds >= 0


def test_apply_then_get_configuration_roundtrip(grpc_stub):
    ack = apply(grpc_stub, 1, ssid="Corp-WiFi", vlan_id=10, location="Lobby", device_type="switch",
                device_name="Lobby AP", mac_address="02:aa:bb:cc:dd:ee")
    assert (ack.status, ack.applied_version) == (pb.APPLIED, 1)
    got = grpc_stub.GetConfiguration(pb.GetConfigurationRequest(), timeout=5)
    assert got.config_version == 1
    assert (got.config.ssid, got.config.vlan_id, got.config.location) == ("Corp-WiFi", 10, "Lobby")
    assert got.last_updated.seconds > 0


def test_unset_field_is_cleared_and_visible_as_absent(grpc_stub):
    apply(grpc_stub, 1, ssid="A", location="Lobby")
    apply(grpc_stub, 2, ssid="A")                       # location omitted -> cleared
    got = grpc_stub.GetConfiguration(pb.GetConfigurationRequest(), timeout=5)
    assert got.config.HasField("ssid") and not got.config.HasField("location")


def test_same_version_is_idempotent_and_old_version_is_stale(grpc_stub):
    apply(grpc_stub, 3, ssid="V3")
    assert apply(grpc_stub, 3, ssid="V3").status == pb.ALREADY_APPLIED
    stale = apply(grpc_stub, 1, ssid="V1")
    assert (stale.status, stale.applied_version) == (pb.STALE_VERSION, 3)
    assert grpc_stub.GetConfiguration(pb.GetConfigurationRequest(), timeout=5).config.ssid == "V3"


def test_invalid_config_rejected_over_the_wire(grpc_stub):
    ack = apply(grpc_stub, 1, vlan_id=9999)
    assert ack.status == pb.INVALID_CONFIG
    assert "vlan_id" in ack.message
    assert ack.applied_version == 0


def test_echo_returns_message_identity_and_version(grpc_stub):
    apply(grpc_stub, 4, ssid="X")
    reply = grpc_stub.Echo(pb.EchoRequest(message="ping-123"), timeout=5)
    assert reply.message == "ping-123"
    assert reply.device_id == "AP-001"
    assert reply.config_version == 4
    assert reply.received_at.seconds > 0


def test_concurrent_applies_end_in_a_consistent_state(grpc_stub):
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        acks = list(pool.map(lambda v: apply(grpc_stub, v, ssid=f"S{v}"), range(1, 21)))
    final = grpc_stub.GetConfiguration(pb.GetConfigurationRequest(), timeout=5)
    assert final.config_version == 20 and final.config.ssid == "S20"   # highest version always wins
    assert all(a.applied_version >= 1 for a in acks)


def test_unreachable_device_raises_unavailable_quickly():
    with grpc.insecure_channel("127.0.0.1:1") as channel:        # nothing listens here
        stub = pb_grpc.DeviceServiceStub(channel)
        with pytest.raises(grpc.RpcError) as err:
            stub.Echo(pb.EchoRequest(message="x"), timeout=2)
    assert err.value.code() in (grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED)


def test_device_restart_keeps_configuration(settings):
    """Stop the server, start a brand-new one on the same database file."""
    def boot():
        server, port = build_server(DeviceService(make_db(settings)), "127.0.0.1", 0, 2)
        server.start()
        return server, pb_grpc.DeviceServiceStub(grpc.insecure_channel(f"127.0.0.1:{port}"))

    server, stub = boot()
    apply(stub, 9, ssid="Survives", vlan_id=42)
    server.stop(grace=None).wait()

    server, stub = boot()
    try:
        got = stub.GetConfiguration(pb.GetConfigurationRequest(), timeout=5)
        assert (got.config_version, got.config.ssid, got.config.vlan_id) == (9, "Survives", 42)
    finally:
        server.stop(grace=None).wait()


def test_negative_vlan_is_a_rejected_ack_not_an_rpc_error(grpc_stub):
    assert apply(grpc_stub, 1, vlan_id=-5).status == pb.INVALID_CONFIG


def test_unexpected_internal_error_returns_internal_and_server_keeps_serving(grpc_stub, service, monkeypatch):
    """If something unforeseen breaks inside the device, the caller gets INTERNAL
    (not a hang or a dead server), and the next RPC still works."""
    def boom():
        raise RuntimeError("disk exploded")

    monkeypatch.setattr(service, "echo", boom)
    with pytest.raises(grpc.RpcError) as err:
        grpc_stub.Echo(pb.EchoRequest(message="x"), timeout=5)
    assert err.value.code() == grpc.StatusCode.INTERNAL
    assert "disk exploded" not in err.value.details()          # internals are not leaked
    monkeypatch.undo()
    assert grpc_stub.Echo(pb.EchoRequest(message="alive"), timeout=5).message == "alive"


def test_healthcheck_echo_is_quiet_but_real_echo_is_logged(grpc_stub, caplog):
    import logging
    with caplog.at_level(logging.INFO, logger="app.grpc_server"):
        grpc_stub.Echo(pb.EchoRequest(message="healthcheck"), timeout=5)
        assert not [r for r in caplog.records if r.message == "Echo"]
        grpc_stub.Echo(pb.EchoRequest(message="controller-echo"), timeout=5)
        assert [r for r in caplog.records if r.message == "Echo"]
