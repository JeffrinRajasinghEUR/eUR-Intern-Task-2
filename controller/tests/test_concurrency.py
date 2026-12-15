"""Concurrent requests: versions must stay unique and controller == device."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import DEVICE_IPS

pytestmark = pytest.mark.asyncio


@pytest.fixture
def async_api(api: TestClient) -> httpx.AsyncClient:
    """Reuse the `api` fixture's overrides (temp DB + fake client) with an async client."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_concurrent_edits_get_unique_versions_and_end_consistent(async_api, fake_client):
    async with async_api as c:
        await c.post("/api/devices", json={"management_ip": DEVICE_IPS[0]})
        results = await asyncio.gather(
            *[c.put("/api/devices/1/config", json={"ssid": f"S{i}"}) for i in range(10)]
        )
        assert {r.status_code for r in results} == {200}
        assert sorted(r.json()["desired_version"] for r in results) == list(range(1, 11))
        cfg = (await c.get("/api/devices/1/config")).json()
        assert cfg["sync_status"] == "SYNCED"
        assert cfg["desired_version"] == cfg["applied_version"] == cfg["live"]["version"] == 10
        assert cfg["desired"]["ssid"] == cfg["live"]["ssid"]   # no lost update


async def test_delete_during_push_reports_removed_device(async_api, fake_client):
    original = fake_client.apply_configuration

    async def slow_apply(ip, port, config):
        await asyncio.sleep(0.2)
        return await original(ip, port, config)

    fake_client.apply_configuration = slow_apply
    async with async_api as c:
        await c.post("/api/devices", json={"management_ip": DEVICE_IPS[0]})
        put = asyncio.create_task(c.put("/api/devices/1/config", json={"ssid": "RACE"}))
        await asyncio.sleep(0.05)
        assert (await c.delete("/api/devices/1")).status_code == 204
        res = await put
        assert res.status_code == 404
        assert "removed while" in res.json()["message"]
