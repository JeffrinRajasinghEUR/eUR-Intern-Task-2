# Day 2 - Settings, logging, database layer, models

**Status:** Done

## Done
- [x] `core/config.py`: all settings from environment variables (ports, timeouts, DB path, echo interval)
- [x] `core/logging.py`: structured JSON logging
- [x] `main.py`: FastAPI `lifespan` (startup/shutdown hooks, ready for the Day 8 monitor); `init_db()` on startup
- [x] `database/`: SQLAlchemy engine, session factory, `get_db()` dependency, SQLite foreign keys enabled
- [x] `models/`: `devices`, `device_configurations`, `device_status_history` + status enums
- [x] Docker: named volume `controller-data` mounted at `/data`; verified data survives container recreation
- [x] Tests: 15 model tests (defaults, duplicates, cascade delete, version start, schema hardening below)

## Schema hardening (post-review)
- [x] `devices.model` and `devices.firmware_version`: device-reported info from `GetDeviceInfo`, never user-edited
- [x] `UTCDateTime` column type: always returns timezone-aware UTC (SQLite alone returns naive); rejects naive input
- [x] CHECK constraints on enum columns (typos rejected by the database), VLAN 1-4094, port range, non-negative counters
- [x] SQLite trigger `trg_devices_management_ip_immutable`: the management IP cannot be changed, even with raw SQL
- [ ] Not fixed by design: no migrations (see README "Known limitations")

- [x] `controller/scripts/seed_sample_data.py`: sample devices/config/history for manual inspection (local DB, `--reset` to wipe)

## Design decisions
- FK column is `device_pk` (points to `devices.id`) to avoid confusion with the `device_id` identity string.
- Extra `devices` columns: `consecutive_failures` (offline-after-2 rule) and `applied_config_version` (sync check).
- Added `desired_device_name` to `device_configurations` so the device name is editable config.
- Statuses stored as strings via enums: HealthStatus (UNKNOWN/ONLINE/OFFLINE), SyncStatus (SYNCED/OUT_OF_SYNC/DEVICE_UNREACHABLE).
- Timestamps stored in UTC.

## Not done here (Day 3)
- REST CRUD endpoints, Pydantic validation, repository layer, CRUD unit tests

## Verify
    cd controller && source ../.venv/bin/activate && python -m pytest -q     # 15 passed
    docker compose up --build -d
    docker exec controller python -c "import sqlite3;print(sqlite3.connect('/data/controller.db').execute(\"select name from sqlite_master where type='table'\").fetchall())"
