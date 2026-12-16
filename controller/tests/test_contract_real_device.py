"""Contract test: the real controller client against the REAL device program.

Starts device/app/main.py as a subprocess (own SQLite file, free port) and runs the
controller's GrpcDeviceClient against it. Proves both sides agree on device.proto.
"""
import asyncio
import os
import socket
import subprocess
import sys
import time

import pytest

from app.grpc_client.base import DeviceConfig
from app.grpc_client.errors import DeviceUnreachableError
from app.grpc_client.grpc_device_client import GrpcDeviceClient
from tests.conftest import ROOT, ensure_stubs

pytestmark = pytest.mark.asyncio


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class RealDevice:
    def __init__(self, tmp_path, device_id="AP-042"):
        self.db = str(tmp_path / "device.db")
        self.port = _free_port()
        self.device_id = device_id
        self.proc: subprocess.Popen | None = None

    def start(self) -> None:
        env = {**os.environ, "DEVICE_ID": self.device_id, "DEVICE_DB_PATH": self.db,
               "DEVICE_GRPC_PORT": str(self.port), "LOG_LEVEL": "WARNING"}
        self.proc = subprocess.Popen([sys.executable, "-m", "app.main"], cwd=ROOT / "device",
                                     env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 10
        while time.time() < deadline:
            with socket.socket() as s:
                s.settimeout(0.2)
                if s.connect_ex(("127.0.0.1", self.port)) == 0:
                    return
            time.sleep(0.1)
        raise RuntimeError("real device did not start")

    def stop(self) -> None:
        if self.proc:
            self.proc.terminate()
            self.proc.wait(timeout=10)
            self.proc = None


@pytest.fixture
def real_device(tmp_path):
    ensure_stubs(ROOT / "device" / "app" / "generated")
    dev = RealDevice(tmp_path)
    dev.start()
    yield dev
    dev.stop()


@pytest.fixture
def client():
    return GrpcDeviceClient(request_timeout=3.0, echo_timeout=2.0)


async def test_identity_and_defaults_from_real_device(real_device, client):
    info = await client.get_device_info("127.0.0.1", real_device.port)
    assert info.device_id == "AP-042"
    assert info.model == "SimAP-100"
    assert info.config.version == 0
    assert info.config.ssid == "Default-SSID" and info.config.vlan_id == 1


async def test_push_and_read_back_roundtrip(real_device, client):
    cfg = DeviceConfig(version=1, device_name="Lobby AP", mac_address="02:aa:bb:cc:dd:ee",
                       ssid="Corp-WiFi", vlan_id=10, location="Lobby", device_type="switch")
    ack = await client.apply_configuration("127.0.0.1", real_device.port, cfg)
    assert ack.success and ack.applied_version == 1
    live = await client.get_configuration("127.0.0.1", real_device.port)
    assert live == cfg


async def test_idempotent_stale_and_invalid_against_real_validation(real_device, client):
    ip, port = "127.0.0.1", real_device.port
    assert (await client.apply_configuration(ip, port, DeviceConfig(version=2, ssid="A"))).success
    again = await client.apply_configuration(ip, port, DeviceConfig(version=2, ssid="A"))
    assert again.success                                                   # ALREADY_APPLIED
    stale = await client.apply_configuration(ip, port, DeviceConfig(version=1, ssid="Old"))
    assert not stale.success and stale.applied_version == 2
    bad = await client.apply_configuration(ip, port, DeviceConfig(version=3, vlan_id=9999))
    assert not bad.success and "vlan_id" in bad.message and bad.applied_version == 2


async def test_cleared_field_really_clears_on_the_device(real_device, client):
    ip, port = "127.0.0.1", real_device.port
    await client.apply_configuration(ip, port, DeviceConfig(version=1, ssid="A", location="Lobby"))
    await client.apply_configuration(ip, port, DeviceConfig(version=2, ssid="A"))
    assert (await client.get_configuration(ip, port)).location is None


async def test_echo_reports_version(real_device, client):
    await client.apply_configuration("127.0.0.1", real_device.port, DeviceConfig(version=7, ssid="A"))
    echo = await client.echo("127.0.0.1", real_device.port)
    assert (echo.device_id, echo.config_version) == ("AP-042", 7)


async def test_stop_then_restart_device_unreachable_then_back_with_data(real_device, client):
    ip, port = "127.0.0.1", real_device.port
    await client.apply_configuration(ip, port, DeviceConfig(version=5, ssid="Persisted"))
    real_device.stop()
    with pytest.raises(DeviceUnreachableError):
        await client.echo(ip, port)
    real_device.start()                                                   # same DB file, same port
    echo = await client.echo(ip, port)
    assert echo.config_version == 5
    assert (await client.get_configuration(ip, port)).ssid == "Persisted"
