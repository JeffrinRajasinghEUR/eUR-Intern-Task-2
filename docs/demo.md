# Live Demonstration Script

Walk through these steps in order to demonstrate every acceptance requirement.

## 0. Start from a clean stack (fast 5 s echo for live demo)
```bash
docker compose down -v
ECHO_INTERVAL_SECONDS=5 ECHO_TIMEOUT_SECONDS=2 docker compose up --build -d
docker compose ps   # wait until ap-001..ap-005 show (healthy)
open http://localhost:3000
```

## 1. Onboard all 5 devices + error handling (React UI)
1. Click **+ Onboard Device** and enter `172.28.0.99` (nonexistent IP) → observe a clean `device_unreachable` error banner without hanging or crashing.
2. Onboard all five containers one by one: `172.28.0.11`, `172.28.0.12`, `172.28.0.13`, `172.28.0.14`, `172.28.0.15`.
3. Try onboarding `172.28.0.11` again → observe `409` duplicate rejection.
4. Show all 5 devices in the **Dashboard** (`Online: 5`, `Synced: 5`) and inspect controller SQLite:
   ```bash
   docker exec controller python -c "import sqlite3;print(sqlite3.connect('/data/controller.db').execute('select id,device_id,management_ip,health_status,sync_status from devices').fetchall())"
   ```

## 2. Configure SSID & VLAN via React → verify gRPC + SQLite persistence
1. Open **AP-002** (`172.28.0.12`) in the UI: note `Management IP` is read-only.
2. Change `SSID` to `Corp-WiFi`, `VLAN ID` to `20`, `Location` to `Floor-2`, and click **Save & Push Config**.
3. Observe green `Version 1 applied by the device` toast, `Desired v1 / Applied v1`, and matching **Desired vs Live Device Copy**.
4. Verify in both SQLite databases (and verify `AP-004` was untouched):
   ```bash
   docker exec ap-002 python -c "import sqlite3;print(sqlite3.connect('/data/device.db').execute('select config_version,ssid,vlan_id,location from applied_config').fetchall())"
   docker exec ap-004 python -c "import sqlite3;print(sqlite3.connect('/data/device.db').execute('select config_version,ssid,vlan_id from applied_config').fetchall())"
   ```

## 3. Observe periodic gRPC Echo
```bash
docker compose logs -f controller   # "echo succeeded" every 5s
docker logs -f ap-001               # "Echo" RPC logs from controller
```

## 4. Outage detection (`OFFLINE` after 2 failures) & automatic reconciliation
1. Stop `ap-003`:
   ```bash
   docker stop ap-003
   ```
2. In the React UI, open **AP-003** (`172.28.0.13`), change `SSID` to `Recovered-WiFi` and `VLAN ID` to `30`, and save → observe yellow warning banner (`Saved on Controller (Not Delivered)` / `DEVICE_UNREACHABLE`).
3. Wait ~10 s (2 missed echoes) and watch **AP-003** flip to `OFFLINE` in the UI (auto-refreshes every 5 s).
4. Restart `ap-003`:
   ```bash
   docker start ap-003
   ```
5. Within ~5 s, watch **AP-003** return to `ONLINE` and automatically sync to `SYNCED` (`v1 / v1`).
6. Scroll down to **Status History** on **AP-003** → shows `UNKNOWN → ONLINE`, `ONLINE → OFFLINE`, `OFFLINE → ONLINE` with timestamps.
7. Confirm `ap-003`'s SQLite DB received the queued config:
   ```bash
   docker exec ap-003 python -c "import sqlite3;print(sqlite3.connect('/data/device.db').execute('select config_version,ssid,vlan_id from applied_config').fetchall())"
   ```

## 5. Persistence across container restarts & Git history
```bash
docker compose restart
# Reload http://localhost:3000 -> all 5 devices and AP-002 / AP-003 configs persist
git log --oneline --graph -n 25
```
