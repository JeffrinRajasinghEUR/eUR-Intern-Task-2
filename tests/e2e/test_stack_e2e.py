"""End-to-end verification against the full 7-container Docker Compose stack.

Run with:
    .venv/bin/python -m pytest tests/e2e -v
"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:3000")
DEVICE_IPS = ["172.28.0.11", "172.28.0.12", "172.28.0.13", "172.28.0.14", "172.28.0.15"]


def _run(cmd: list[str], *, env: dict[str, str] | None = None, check: bool = True) -> str:
    merged_env = {**os.environ, **(env or {})}
    res = subprocess.run(
        cmd,
        cwd=ROOT,
        env=merged_env,
        capture_output=True,
        text=True,
        check=check,
    )
    return res.stdout


def _wait_until(predicate, timeout: float = 30.0, interval: float = 0.5, label: str = "condition"):
    deadline = time.monotonic() + timeout
    last_err = None
    while time.monotonic() < deadline:
        try:
            val = predicate()
            if val:
                return val
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(interval)
    raise AssertionError(f"Timed out waiting for {label} (last_err={last_err})")


def _wait_stack_healthy() -> None:
    def _ready() -> bool:
        r = httpx.get(f"{BASE_URL}/healthz", timeout=2.0)
        if r.status_code != 200 or r.json().get("status") != "ok":
            return False
        for i in range(1, 6):
            status = _run(
                ["docker", "inspect", "-f", "{{.State.Health.Status}}", f"ap-00{i}"]
            ).strip()
            if status != "healthy":
                return False
        return True

    _wait_until(_ready, timeout=45.0, interval=1.0, label="Compose stack healthy")


@pytest.fixture(scope="module")
def compose_stack():
    """Start from clean databases with a short echo interval so outage/recovery completes quickly."""
    _run(["docker", "compose", "down", "-v"], check=False)
    shutil.rmtree(ROOT / "data", ignore_errors=True)
    _run(
        ["docker", "compose", "up", "--build", "-d"],
        env={"ECHO_INTERVAL_SECONDS": "3", "ECHO_TIMEOUT_SECONDS": "2"},
    )
    _wait_stack_healthy()
    yield
    if os.environ.get("E2E_KEEP_DATA") != "1":
        _run(["docker", "compose", "down", "-v"], check=False)
        shutil.rmtree(ROOT / "data", ignore_errors=True)
        _run(["docker", "compose", "up", "-d"])
        _wait_stack_healthy()


def test_full_acceptance_workflow(compose_stack):
    with httpx.Client(base_url=BASE_URL, timeout=15.0) as client:
        # 1. React UI + nginx proxy
        home = client.get("/")
        assert home.status_code == 200
        assert "NetCtl" in home.text
        assert client.get("/healthz").json() == {"status": "ok"}

        # 2. Onboard all 5 APs by IP
        onboarded = []
        for idx, ip in enumerate(DEVICE_IPS, start=1):
            resp = client.post("/api/devices", json={"management_ip": ip})
            assert resp.status_code == 201, resp.text
            body = resp.json()
            assert body["device_id"] == f"AP-00{idx}"
            assert body["health_status"] == "ONLINE"
            assert body["sync_status"] == "SYNCED"
            onboarded.append(body)

        ap2 = next(d for d in onboarded if d["device_id"] == "AP-002")
        ap3 = next(d for d in onboarded if d["device_id"] == "AP-003")
        ap4 = next(d for d in onboarded if d["device_id"] == "AP-004")

        # 3. Nonexistent IP fails gracefully (502, not a hang or crash)
        missing = client.post("/api/devices", json={"management_ip": "172.28.0.99"})
        assert missing.status_code == 502
        assert missing.json()["error"] == "device_unreachable"

        # 4. Duplicate IP -> 409
        dup = client.post("/api/devices", json={"management_ip": "172.28.0.11"})
        assert dup.status_code == 409
        assert dup.json()["error"] == "conflict"

        # 5. Controller SQLite contains all 5 devices
        ctrl_count = _run(
            [
                "docker",
                "exec",
                "controller",
                "python",
                "-c",
                "import sqlite3;print(sqlite3.connect('/data/controller.db').execute('select count(*) from devices').fetchone()[0])",
            ]
        ).strip()
        assert ctrl_count == "5"

        # 6-8. Configure AP-002 via API, verify gRPC isolation and both SQLite DBs
        upd = client.put(
            f"/api/devices/{ap2['id']}/config",
            json={"ssid": "E2E-Corp", "vlan_id": 20, "location": "Lab-Floor"},
        )
        assert upd.status_code == 200
        upd_body = upd.json()
        assert upd_body["delivered"] is True
        assert upd_body["sync_status"] == "SYNCED"
        assert upd_body["desired_version"] == upd_body["applied_version"] == 1

        cfg_view = client.get(f"/api/devices/{ap2['id']}/config").json()
        assert cfg_view["device_reachable"] is True
        assert cfg_view["live"]["ssid"] == "E2E-Corp"
        assert cfg_view["live"]["vlan_id"] == 20

        # AP-004 was not touched
        ap4_cfg = client.get(f"/api/devices/{ap4['id']}/config").json()
        assert ap4_cfg["live"]["ssid"] == "Default-SSID"
        assert ap4_cfg["live"]["version"] == 0

        # Both SQLite DBs agree on AP-002
        ap2_row = json.loads(
            _run(
                [
                    "docker",
                    "exec",
                    "ap-002",
                    "python",
                    "-c",
                    "import json,sqlite3;print(json.dumps(sqlite3.connect('/data/device.db').execute('select config_version,ssid,vlan_id,location from applied_config').fetchone()))",
                ]
            )
        )
        assert ap2_row == [1, "E2E-Corp", 20, "Lab-Floor"]

        # 9. Immutable management_ip rejected (422)
        imm = client.put(f"/api/devices/{ap2['id']}", json={"management_ip": "172.28.0.50"})
        assert imm.status_code == 422

        # 10. Observe periodic Echo in controller + device logs
        _wait_until(
            lambda: "echo succeeded" in _run(["docker", "compose", "logs", "--tail=100", "controller"]),
            timeout=10.0,
            interval=0.5,
            label="controller periodic echo log",
        )
        assert '"rpc": "Echo"' in _run(["docker", "logs", "--tail=50", "ap-001"])

        # 11-12. Stop AP-003, stage config while down, verify OFFLINE after 2 failed echoes
        _run(["docker", "stop", "ap-003"])
        pending = client.put(
            f"/api/devices/{ap3['id']}/config",
            json={"ssid": "Auto-Heal", "vlan_id": 33},
        )
        assert pending.status_code == 200
        assert pending.json()["delivered"] is False
        assert pending.json()["sync_status"] == "DEVICE_UNREACHABLE"

        offline_dev = _wait_until(
            lambda: (
                d
                if (d := client.get(f"/api/devices/{ap3['id']}").json())["health_status"] == "OFFLINE"
                else None
            ),
            timeout=25.0,
            interval=0.5,
            label="AP-003 transition to OFFLINE",
        )
        assert offline_dev["sync_status"] == "DEVICE_UNREACHABLE"
        failures = _run(
            [
                "docker",
                "exec",
                "controller",
                "python",
                "-c",
                f"import sqlite3;print(sqlite3.connect('/data/controller.db').execute('select consecutive_failures from devices where id={ap3['id']}').fetchone()[0])",
            ]
        ).strip()
        assert int(failures) >= 2

        # 13-15. Restart AP-003 -> returns ONLINE and auto-reconciles v1 to device SQLite
        _run(["docker", "start", "ap-003"])
        recovered = _wait_until(
            lambda: (
                d
                if (d := client.get(f"/api/devices/{ap3['id']}").json())["health_status"] == "ONLINE"
                and d["sync_status"] == "SYNCED"
                else None
            ),
            timeout=20.0,
            interval=0.5,
            label="AP-003 recovery and auto-reconciliation",
        )
        assert recovered["applied_config_version"] == 1

        ap3_row = json.loads(
            _run(
                [
                    "docker",
                    "exec",
                    "ap-003",
                    "python",
                    "-c",
                    "import json,sqlite3;print(json.dumps(sqlite3.connect('/data/device.db').execute('select config_version,ssid,vlan_id from applied_config').fetchone()))",
                ]
            )
        )
        assert ap3_row == [1, "Auto-Heal", 33]

        # 16. Status history recorded ONLINE -> OFFLINE -> ONLINE (newest first)
        hist = client.get(f"/api/devices/{ap3['id']}/history").json()
        assert [row["current_status"] for row in hist] == ["ONLINE", "OFFLINE", "ONLINE"]

        # Summary matches full healthy synced fleet
        assert client.get("/api/summary").json() == {
            "total": 5,
            "online": 5,
            "offline": 0,
            "unknown": 0,
            "synced": 5,
            "out_of_sync": 0,
            "device_unreachable": 0,
        }

        # 17. Persistence across container restarts
        _run(["docker", "compose", "restart"])
        _wait_stack_healthy()
        devices_after = client.get("/api/devices").json()
        assert len(devices_after) == 5
        ap2_after = next(d for d in devices_after if d["device_id"] == "AP-002")
        assert ap2_after["configuration"]["ssid"] == "E2E-Corp"
        assert ap2_after["applied_config_version"] == 1
