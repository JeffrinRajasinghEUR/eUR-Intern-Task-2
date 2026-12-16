"""Configuration validation, versioning, push, and failure handling."""
import pytest

from tests.conftest import DEVICE_IPS

IP = DEVICE_IPS[0]


@pytest.fixture
def device(api):
    return api.post("/api/devices", json={"management_ip": IP}).json()


def put_config(api, body, pk=1):
    return api.put(f"/api/devices/{pk}/config", json=body)


# ---------------------------------------------------------------- happy path
def test_update_config_pushes_to_device_and_syncs(api, device, fake_client):
    r = put_config(api, {"ssid": "Corp-WiFi", "vlan_id": 10, "location": "Lobby"})
    assert r.status_code == 200
    body = r.json()
    assert body["delivered"] is True
    assert body["sync_status"] == "SYNCED"
    assert body["desired_version"] == body["applied_version"] == 1
    assert body["desired"]["ssid"] == "Corp-WiFi" and body["desired"]["vlan_id"] == 10
    # the correct device received exactly this
    on_device = fake_client.device(IP).config
    assert (on_device.version, on_device.ssid, on_device.vlan_id) == (1, "Corp-WiFi", 10)


def test_only_target_device_is_changed(api, fake_client):
    for ip in DEVICE_IPS[:2]:
        api.post("/api/devices", json={"management_ip": ip})
    put_config(api, {"ssid": "Only-AP1"}, pk=1)
    assert fake_client.device(DEVICE_IPS[0]).config.ssid == "Only-AP1"
    assert fake_client.device(DEVICE_IPS[1]).config.ssid == "Default-SSID"


def test_version_increments_monotonically(api, device):
    versions = [put_config(api, {"ssid": f"S{i}"}).json()["desired_version"] for i in range(3)]
    assert versions == [1, 2, 3]


def test_no_change_does_not_bump_version_or_push(api, device, fake_client):
    put_config(api, {"ssid": "Same"})
    pushes = len(fake_client.device(IP).applied_log)
    r = put_config(api, {"ssid": "Same"})
    assert r.json()["desired_version"] == 1
    assert "No changes" in r.json()["message"]
    assert len(fake_client.device(IP).applied_log) == pushes


def test_mac_is_normalised(api, device):
    r = put_config(api, {"mac_address": "AA-BB-CC-DD-EE-FF"})
    assert r.json()["desired"]["mac_address"] == "aa:bb:cc:dd:ee:ff"


def test_put_device_updates_descriptive_fields_and_pushes(api, device, fake_client):
    r = api.put("/api/devices/1", json={"device_name": "Lobby AP", "device_type": "switch"})
    assert r.status_code == 200
    assert r.json()["configuration"]["device_name"] == "Lobby AP"
    assert r.json()["desired_config_version"] == 1
    assert fake_client.device(IP).config.device_name == "Lobby AP"


# ------------------------------------------------------------ validation (422)
@pytest.mark.parametrize(
    "body",
    [
        {"vlan_id": 0},
        {"vlan_id": 4095},
        {"vlan_id": "ten"},
        {"vlan_id": True},
        {"ssid": ""},
        {"ssid": "x" * 33},
        {"mac_address": "not-a-mac"},
        {"mac_address": "aa:bb:cc:dd:ee"},
        {"device_type": "toaster"},
        {"device_name": "x" * 65},
        {"location": "x" * 129},
        {},                      # nothing to update
        {"vlan_id": 0, "location": None},   # one bad field poisons the request
        {"unknown_field": 1},
    ],
)
def test_invalid_config_rejected(api, device, body):
    r = put_config(api, body)
    assert r.status_code == 422, body
    assert r.json()["error"] == "validation_error"
    assert api.get("/api/devices/1").json()["desired_config_version"] == 0  # nothing saved


@pytest.mark.parametrize("field", ["management_ip", "device_id"])
def test_management_ip_and_identity_are_immutable(api, device, field):
    for url in ("/api/devices/1", "/api/devices/1/config"):
        r = api.put(url, json={field: "172.28.0.99", "device_name": "X"})
        assert r.status_code == 422
        assert "immutable" in r.json()["details"][0]["message"]
    assert api.get("/api/devices/1").json()["management_ip"] == IP


def test_config_edit_of_unknown_device_is_404(api):
    assert put_config(api, {"ssid": "X"}, pk=42).status_code == 404


# ------------------------------------------------------------ delivery failures
def test_unreachable_device_keeps_desired_config_and_is_flagged(api, device, fake_client):
    fake_client.set_reachable(IP, False)
    r = put_config(api, {"ssid": "Offline-Change"})
    assert r.status_code == 200                      # saved, not an HTTP error
    body = r.json()
    assert body["delivered"] is False
    assert body["sync_status"] == "DEVICE_UNREACHABLE"
    assert body["desired_version"] == 1 and body["applied_version"] == 0
    assert body["desired"]["ssid"] == "Offline-Change"   # desired config retained
    assert "unreachable" in body["message"]
    assert api.get("/api/devices/1").json()["sync_status"] == "DEVICE_UNREACHABLE"


def test_rejected_push_marks_out_of_sync(api, device, fake_client):
    fake_client.reject_next_apply(IP, "bad vlan on hardware")
    body = put_config(api, {"vlan_id": 77}).json()
    assert body["sync_status"] == "OUT_OF_SYNC"
    assert body["delivered"] is False
    assert "bad vlan on hardware" in body["message"]
    assert body["desired_version"] == 1 and body["applied_version"] == 0


def test_version_keeps_increasing_after_failed_push(api, device, fake_client):
    fake_client.set_reachable(IP, False)
    put_config(api, {"ssid": "A"})
    fake_client.set_reachable(IP, True)
    body = put_config(api, {"ssid": "B"}).json()
    assert body["desired_version"] == 2
    assert body["sync_status"] == "SYNCED" and body["applied_version"] == 2


# ----------------------------------------------------------------- GET config
def test_get_config_shows_desired_and_live_copy(api, device):
    put_config(api, {"ssid": "Live-Check"})
    body = api.get("/api/devices/1/config").json()
    assert body["desired"]["ssid"] == "Live-Check"
    assert body["device_reachable"] is True
    assert body["live"]["ssid"] == "Live-Check" and body["live"]["version"] == 1


def test_get_config_when_device_unreachable_returns_controller_copy(api, device, fake_client):
    fake_client.set_reachable(IP, False)
    body = api.get("/api/devices/1/config").json()
    assert body["device_reachable"] is False and body["live"] is None
    assert body["desired"]["ssid"] == "Default-SSID"


def test_get_config_404(api):
    assert api.get("/api/devices/9/config").status_code == 404


# ------------------------------------------------------- clearing fields (null)
def test_explicit_null_clears_a_field(api, device, fake_client):
    put_config(api, {"location": "Lobby"})
    r = put_config(api, {"location": None})
    assert r.status_code == 200
    assert r.json()["desired"]["location"] is None
    assert r.json()["desired_version"] == 2
    assert fake_client.device(IP).config.location is None


def test_omitted_field_is_unchanged_but_null_is_not(api, device):
    put_config(api, {"location": "Lobby", "ssid": "Keep"})
    body = put_config(api, {"ssid": "New"}).json()
    assert body["desired"]["location"] == "Lobby"          # omitted -> unchanged


# ------------------------------------------------- non-network device failures
def test_protocol_error_on_push_marks_out_of_sync_with_reason(api, device, fake_client, monkeypatch):
    from app.grpc_client.errors import DeviceProtocolError

    async def broken(ip, port, config):
        raise DeviceProtocolError(f"{ip}:{port}", "INTERNAL: internal device error")

    monkeypatch.setattr(fake_client, "apply_configuration", broken)
    body = put_config(api, {"ssid": "X"}).json()
    assert body["sync_status"] == "OUT_OF_SYNC" and body["delivered"] is False
    assert "INTERNAL" in body["message"] and body["desired_version"] == 1


def test_protocol_error_when_reading_live_config_falls_back_to_controller_copy(api, device, fake_client, monkeypatch):
    from app.grpc_client.errors import DeviceProtocolError

    async def broken(ip, port):
        raise DeviceProtocolError(f"{ip}:{port}", "INTERNAL: x")

    monkeypatch.setattr(fake_client, "get_configuration", broken)
    body = api.get("/api/devices/1/config").json()
    assert body["device_reachable"] is False and body["live"] is None
