"""Onboarding, listing, details, delete, summary, history."""
from tests.conftest import DEVICE_IPS


def onboard(api, ip=DEVICE_IPS[0], **extra):
    return api.post("/api/devices", json={"management_ip": ip, **extra})


def test_healthz(api):
    assert api.get("/healthz").json() == {"status": "ok"}


def test_onboard_success_stores_info_from_device(api):
    r = onboard(api)
    assert r.status_code == 201
    body = r.json()
    assert body["device_id"] == "AP-001"          # identity comes from the device
    assert body["management_ip"] == "172.28.0.11"
    assert body["model"] == "SimAP-100" and body["firmware_version"] == "1.0.0"
    assert body["health_status"] == "ONLINE"
    assert body["sync_status"] == "SYNCED"
    assert body["desired_config_version"] == body["applied_config_version"] == 0
    assert body["configuration"]["ssid"] == "Default-SSID"  # adopted from the device
    assert body["last_seen"] is not None


def test_timestamps_are_serialised_as_utc(api):
    body = onboard(api).json()
    assert body["created_at"].endswith("Z") or body["created_at"].endswith("+00:00")


def test_onboard_writes_one_history_row(api):
    pk = onboard(api).json()["id"]
    history = api.get(f"/api/devices/{pk}/history").json()
    assert len(history) == 1
    assert history[0]["previous_status"] == "UNKNOWN" and history[0]["current_status"] == "ONLINE"


def test_duplicate_ip_rejected_with_409(api):
    assert onboard(api).status_code == 201
    r = onboard(api)
    assert r.status_code == 409
    assert r.json()["error"] == "conflict"


def test_duplicate_device_id_rejected_with_409(api, fake_client):
    """A second IP that reports an already-registered DEVICE_ID."""
    assert onboard(api).status_code == 201
    fake_client.add_device("172.28.0.99", "AP-001")
    r = onboard(api, "172.28.0.99")
    assert r.status_code == 409
    assert "AP-001" in r.json()["message"]
    assert len(api.get("/api/devices").json()) == 1


def test_unreachable_ip_fails_gracefully_with_502(api):
    r = onboard(api, "172.28.0.200")
    assert r.status_code == 502
    body = r.json()
    assert body["error"] == "device_unreachable"
    assert "172.28.0.200" in body["message"]
    assert api.get("/api/devices").json() == []   # nothing was stored


def test_onboard_rejects_invalid_ip(api):
    for bad in ["999.1.1.1", "abc", "", "127.0.0.1", "0.0.0.0", "172.28.0"]:
        r = onboard(api, bad)
        assert r.status_code == 422, bad
        assert r.json()["error"] == "validation_error"


def test_onboard_rejects_client_supplied_identity(api):
    r = api.post("/api/devices", json={"management_ip": DEVICE_IPS[0], "device_id": "FAKE-1"})
    assert r.status_code == 422


def test_list_get_and_not_found(api):
    for ip in DEVICE_IPS:
        onboard(api, ip)
    assert [d["device_id"] for d in api.get("/api/devices").json()] == ["AP-001", "AP-002", "AP-003"]
    assert api.get("/api/devices/1").json()["device_id"] == "AP-001"
    r = api.get("/api/devices/999")
    assert r.status_code == 404 and r.json()["error"] == "not_found"


def test_list_filters_and_search(api):
    for ip in DEVICE_IPS:
        onboard(api, ip)
    assert len(api.get("/api/devices", params={"search": "AP-002"}).json()) == 1
    assert len(api.get("/api/devices", params={"search": "172.28.0"}).json()) == 3
    assert len(api.get("/api/devices", params={"health_status": "OFFLINE"}).json()) == 0
    assert api.get("/api/devices", params={"health_status": "BOGUS"}).status_code == 422


def test_delete_device_then_404_and_can_reonboard(api):
    pk = onboard(api).json()["id"]
    assert api.delete(f"/api/devices/{pk}").status_code == 204
    assert api.get(f"/api/devices/{pk}").status_code == 404
    assert api.delete(f"/api/devices/{pk}").status_code == 404
    assert onboard(api).status_code == 201


def test_summary_counts(api):
    for ip in DEVICE_IPS:
        onboard(api, ip)
    api.put("/api/devices/1/config", json={"ssid": "X"})
    s = api.get("/api/summary").json()
    assert s == {"total": 3, "online": 3, "offline": 0, "unknown": 0,
                 "synced": 3, "out_of_sync": 0, "device_unreachable": 0}


def test_history_pagination_validation_and_404(api):
    pk = onboard(api).json()["id"]
    assert api.get(f"/api/devices/{pk}/history", params={"limit": 0}).status_code == 422
    assert api.get(f"/api/devices/{pk}/history", params={"limit": 1, "offset": 5}).json() == []
    assert api.get("/api/devices/999/history").status_code == 404


def test_validation_error_format_lists_fields(api):
    r = api.post("/api/devices", json={"management_ip": "nope"})
    body = r.json()
    assert body["error"] == "validation_error"
    assert body["details"][0]["field"] == "management_ip"


def test_search_treats_wildcards_literally(api):
    for ip in DEVICE_IPS:
        onboard(api, ip)
    for wildcard in ("%", "_", "AP-0%"):
        assert api.get("/api/devices", params={"search": wildcard}).json() == []


def test_device_reporting_invalid_config_gets_clear_502_not_409(api, fake_client):
    from dataclasses import replace
    dev = fake_client.device(DEVICE_IPS[0])
    dev.config = replace(dev.config, vlan_id=5000)
    r = onboard(api)
    assert r.status_code == 502
    assert r.json()["error"] == "invalid_device_response"
    assert api.get("/api/devices").json() == []


def test_protocol_error_at_onboarding_is_a_clean_502(api, fake_client, monkeypatch):
    from app.grpc_client.errors import DeviceProtocolError

    async def broken(ip, port):
        raise DeviceProtocolError(f"{ip}:{port}", "UNIMPLEMENTED: no such method")

    monkeypatch.setattr(fake_client, "get_device_info", broken)
    r = onboard(api)
    assert r.status_code == 502 and r.json()["error"] == "invalid_device_response"
    assert api.get("/api/devices").json() == []
