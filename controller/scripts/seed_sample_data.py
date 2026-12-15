"""Insert sample devices, desired configs and status history for manual checks.

Usage (from the controller/ folder):
    python scripts/seed_sample_data.py            # add sample data
    python scripts/seed_sample_data.py --reset    # wipe tables first
Writes to CONTROLLER_DB_PATH (default ./data/controller.db).
"""
import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402

import app.models  # noqa: E402,F401
from app.database.session import SessionLocal, init_db  # noqa: E402
from app.models import (Device, DeviceConfiguration, DeviceStatusHistory,  # noqa: E402
                        HealthStatus, SyncStatus)

NOW = datetime.now(timezone.utc)

# (device_id, ip, health, sync, failures, applied_ver, desired_ver, ssid, vlan, location)
SAMPLES = [
    ("AP-001", "172.28.0.11", HealthStatus.ONLINE, SyncStatus.SYNCED, 0, 3, 3, "Corp-WiFi", 10, "Lobby"),
    ("AP-002", "172.28.0.12", HealthStatus.ONLINE, SyncStatus.OUT_OF_SYNC, 0, 1, 2, "Guest-WiFi", 20, "Cafeteria"),
    ("AP-003", "172.28.0.13", HealthStatus.OFFLINE, SyncStatus.DEVICE_UNREACHABLE, 2, 1, 1, "Corp-WiFi", 10, "Floor 2"),
    ("AP-004", "172.28.0.14", HealthStatus.UNKNOWN, SyncStatus.SYNCED, 0, 0, 0, None, None, None),
]


def seed(reset: bool) -> None:
    init_db()
    with SessionLocal() as db:
        if reset:
            for model in (DeviceStatusHistory, DeviceConfiguration, Device):
                db.execute(delete(model))
        for i, (dev_id, ip, health, sync, fails, applied, desired, ssid, vlan, loc) in enumerate(SAMPLES, 1):
            if db.scalar(select(Device).where(Device.device_id == dev_id)):
                continue
            d = Device(device_id=dev_id, management_ip=ip, grpc_port=50051,
                       model="SimAP-100", firmware_version="1.0.0",
                       health_status=health, sync_status=sync,
                       consecutive_failures=fails, applied_config_version=applied,
                       last_seen=NOW if health == HealthStatus.ONLINE else None)
            d.configuration = DeviceConfiguration(
                desired_device_name=f"Access Point {i}", desired_ssid=ssid,
                desired_vlan_id=vlan, desired_location=loc,
                desired_mac_address=f"02:00:00:00:00:{i:02x}",
                desired_device_type="access-point", config_version=desired)
            if health != HealthStatus.UNKNOWN:
                d.history.append(DeviceStatusHistory(
                    previous_status=HealthStatus.UNKNOWN, current_status=HealthStatus.ONLINE,
                    timestamp=NOW - timedelta(hours=2), details="first echo ok"))
            if health == HealthStatus.OFFLINE:
                d.history.append(DeviceStatusHistory(
                    previous_status=HealthStatus.ONLINE, current_status=HealthStatus.OFFLINE,
                    timestamp=NOW - timedelta(minutes=5), details="2 consecutive echo failures"))
            db.add(d)
        db.commit()
    print("seeded ->", SessionLocal.kw["bind"].url)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    seed(ap.parse_args().reset)
