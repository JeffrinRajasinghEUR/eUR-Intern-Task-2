# Module: Device service (proto, SQLite, gRPC server, containers)

**Status:** Done

## What it is
Five independent simulated access points built from ONE image. Each runs a gRPC
server, keeps its own SQLite database on its own Docker volume, and gets its
identity from the `DEVICE_ID` environment variable.

## Pieces
| File | Responsibility |
|---|---|
| `proto/device.proto` | Shared contract: `DeviceService` with GetDeviceInfo, ApplyConfiguration, GetConfiguration, Echo |
| `scripts/gen_protos.sh` | Generates Python stubs (build time / tests). Output is git-ignored. |
| `device/app/config.py` | Env-based settings; `DEVICE_ID` required |
| `device/app/database.py` | SQLite: identity + applied config + version + timestamp; atomic compare-and-set |
| `device/app/device_service.py` | Validation and apply/read/echo logic (no gRPC knowledge) |
| `device/app/grpc_server.py` | protobuf <-> service translation; errors never crash the server |
| `device/app/main.py` | Startup, graceful SIGTERM shutdown |
| `device/app/healthcheck.py` | Docker HEALTHCHECK (local Echo) |
| `device/app/probe.py` | Developer tool: call any device's RPCs by hand |
| `device/Dockerfile`, `docker-compose.yml` | Image + 5 services, static IPs .11-.15, one volume each |

## Behaviour worth knowing
- **Version rule:** higher version = applied; same = `ALREADY_APPLIED` (no-op); lower = `STALE_VERSION` (rejected). This makes re-pushes safe.
- **Atomic apply:** one transaction; after a crash the device holds the old or the new version, never half.
- **Device validates on its own** (VLAN 1-4094, SSID <=32, MAC format, type list) and answers `INVALID_CONFIG`.
- **Full replace:** a push carries the complete config; fields left out are cleared (`optional` proto fields).
- **First boot** seeds version 0 with defaults; **later boots** never reset them.
- **Identity guard:** a volume that belongs to another `DEVICE_ID` makes the container refuse to start.
- Unreachable devices surface as gRPC `UNAVAILABLE` **or** `DEADLINE_EXCEEDED` (a stopped container drops packets): the controller client must treat both as "unreachable".

## Tests
    cd device && source ../.venv/bin/activate && python -m pytest -q     # 35 passed
Unit: database, validation, version rules, MAC derivation. Integration (real gRPC server): all 4 RPCs, idempotency,
stale/invalid, cleared fields, concurrent applies, restart keeps data, unreachable device, internal-error protection.

## Try it
    docker compose up --build -d && docker compose ps          # 5 devices (healthy) + controller
    docker exec ap-001 python -m app.probe 172.28.0.12 info
    docker exec ap-001 python -m app.probe 172.28.0.12 apply --version 1 --set ssid=Lab --set vlan_id=20
    docker exec ap-002 python -c "import sqlite3;print(sqlite3.connect('/data/device.db').execute('select config_version,ssid,vlan_id from applied_config').fetchall())"
    docker restart ap-002     # config survives
Note: macOS cannot reach 172.28.x.x directly, so call devices from inside a container as above.
