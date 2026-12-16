import sqlite3

import pytest

from app.database import ConfigFields, DeviceDatabase, Identity, IdentityMismatchError
from app.device_service import default_config
from tests.conftest import make_db


def test_first_boot_seeds_identity_and_version_zero(db, settings):
    assert db.get_identity() == Identity("AP-001", settings.model, settings.firmware_version)
    cfg = db.get_config()
    assert cfg.version == 0
    assert cfg.fields == default_config(settings)
    assert cfg.updated_at.tzinfo is not None


def test_apply_newer_version_stores_everything(db):
    new = ConfigFields("Lobby AP", "02:00:00:00:00:99", "Corp", 10, "Lobby", "switch")
    assert db.apply_if_newer(3, new) == ("APPLIED", 3)
    stored = db.get_config()
    assert (stored.version, stored.fields) == (3, new)


def test_same_version_is_a_noop_and_older_is_stale(db):
    db.apply_if_newer(5, ConfigFields(ssid="A"))
    assert db.apply_if_newer(5, ConfigFields(ssid="DIFFERENT")) == ("ALREADY_APPLIED", 5)
    assert db.apply_if_newer(2, ConfigFields(ssid="OLD")) == ("STALE_VERSION", 5)
    assert db.get_config().fields.ssid == "A"      # untouched by both


def test_full_replace_clears_fields_not_supplied(db):
    db.apply_if_newer(1, ConfigFields(ssid="A", location="Lobby"))
    db.apply_if_newer(2, ConfigFields(ssid="A"))
    assert db.get_config().fields.location is None


def test_data_survives_restart(settings):
    db = make_db(settings)
    db.apply_if_newer(7, ConfigFields(ssid="Persist", vlan_id=30))
    reopened = make_db(settings)                  # simulates a container restart
    stored = reopened.get_config()
    assert (stored.version, stored.fields.ssid, stored.fields.vlan_id) == (7, "Persist", 30)


def test_restart_does_not_reset_to_defaults(settings):
    make_db(settings).apply_if_newer(4, ConfigFields(ssid="Keep"))
    again = make_db(settings)
    assert again.get_config().version == 4


def test_database_refuses_a_different_identity(settings, tmp_path):
    make_db(settings)
    other = DeviceDatabase(settings.db_path)
    with pytest.raises(IdentityMismatchError):
        other.initialise(Identity("AP-999", "m", "1"), ConfigFields())


def test_database_rejects_out_of_range_vlan_directly(db):
    conn = sqlite3.connect(db.path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE applied_config SET vlan_id = 5000")


def test_only_one_row_allowed(db):
    conn = sqlite3.connect(db.path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO device_identity VALUES (2, 'X', 'm', '1', 't')")
