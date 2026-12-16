import pytest

from app.database import ConfigFields
from app.device_service import derive_mac, validate


def test_mac_is_stable_unique_and_well_formed():
    assert derive_mac("AP-001") == derive_mac("AP-001")
    assert len({derive_mac(f"AP-00{i}") for i in range(1, 6)}) == 5
    first_octet = int(derive_mac("AP-001").split(":")[0], 16)
    assert first_octet & 0b10 and not first_octet & 0b1   # locally administered, unicast


def test_apply_outcomes(service):
    ok = service.apply_configuration(1, ConfigFields(ssid="A"))
    assert (ok.status, ok.applied_version) == ("APPLIED", 1)
    again = service.apply_configuration(1, ConfigFields(ssid="A"))
    assert (again.status, again.applied_version) == ("ALREADY_APPLIED", 1)
    stale = service.apply_configuration(0, ConfigFields(ssid="Z"))
    assert (stale.status, stale.applied_version) == ("STALE_VERSION", 1)


@pytest.mark.parametrize("bad", [
    ConfigFields(vlan_id=0), ConfigFields(vlan_id=4095),
    ConfigFields(ssid=""), ConfigFields(ssid="x" * 33),
    ConfigFields(mac_address="AA:BB:CC:DD:EE:FF"),   # device wants lowercase canonical form
    ConfigFields(mac_address="nope"),
    ConfigFields(device_type="toaster"),
    ConfigFields(device_name="x" * 65), ConfigFields(location="x" * 129),
])
def test_invalid_config_is_rejected_and_not_stored(service, bad):
    outcome = service.apply_configuration(1, bad)
    assert outcome.status == "INVALID_CONFIG"
    assert service.get_configuration().version == 0


def test_negative_version_rejected(service):
    assert service.apply_configuration(-1, ConfigFields()).status == "INVALID_CONFIG"


def test_validate_accepts_empty_and_complete():
    assert validate(ConfigFields()) == []
    assert validate(ConfigFields("n", "aa:bb:cc:dd:ee:ff", "s", 4094, "l", "gateway")) == []


def test_echo_reports_identity_and_version(service):
    service.apply_configuration(2, ConfigFields(ssid="A"))
    assert service.echo() == ("AP-001", 2)
