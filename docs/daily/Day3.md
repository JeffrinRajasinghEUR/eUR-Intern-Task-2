# Day 3 - REST APIs, validation, unit tests (Milestone 1)

**Status:** Done - Milestone 1: REST APIs operational (device side simulated by a fake client)

## Layers built (top to bottom)
| Layer | Files | Responsibility |
|---|---|---|
| Routes | `api/devices.py`, `summary.py`, `health.py`, `deps.py` | HTTP <-> service calls only, no logic |
| Schemas | `schemas/device.py` | Pydantic validation and response shapes |
| Services | `services/device_service.py`, `status.py` | Business rules (409s, immutable IP, versions, push outcome) |
| Repository | `repositories/device_repository.py` | The only code that builds queries; never commits |
| Device client | `grpc_client/{base,fake,errors}.py` | Interface mirroring the 4 RPCs; fake today, gRPC on Day 5 |
| Core | `core/errors.py`, `core/locks.py` | One JSON error format; per-device lock for config pushes |

## Done
- [x] All 10 endpoints: devices CRUD, config GET/PUT, history, summary, healthz
- [x] Validation: IPv4 (no loopback/0.0.0.0/multicast), MAC (normalised to aa:bb:..), VLAN 1-4094, SSID 1-32, name/location limits, device type enum
- [x] Management IP (and `device_id`) immutable: rejected with 422 on both PUT routes, plus the DB trigger from Day 2
- [x] Duplicate IP / DEVICE_ID -> 409 (service pre-check + DB UNIQUE as safety net)
- [x] Unreachable IP at onboarding -> clean 502 JSON error, nothing stored
- [x] Config version increments by 1 per real change; unchanged values do not bump or push
- [x] Desired config saved BEFORE pushing; failed push keeps it and sets DEVICE_UNREACHABLE / OUT_OF_SYNC (HTTP 200, `delivered:false`)
- [x] Timestamps serialised as UTC with `Z`
- [x] Consistent JSON errors: `{"error","message","details?"}`
- [x] 68 tests (CRUD, validation, duplicates, immutability, versions, push failures, status transitions, concurrency); mutation-checked

## Decisions
- Fake device client selected by `DEVICE_CLIENT=fake` (Docker default until Day 5). Unknown IPs behave as unreachable.
- Onboarding adopts the device's existing config (desired == applied) so re-onboarding is safe.
- Partial updates: omitted fields are unchanged; an explicit `null` clears a field.
- `PUT /devices/{id}` (name, location, type) and `PUT /devices/{id}/config` (all six) share one service method.
- DB work runs in a worker thread; the network step runs with no DB transaction open.

## Review findings (fixed)
- Device reporting out-of-range data at onboarding returned a misleading 409 -> now 502 `invalid_device_response`
- Fields could not be cleared -> explicit `null` now clears (omitted = unchanged)
- Search treated `%`/`_` as wildcards -> now matched literally
- Delete during an in-flight push gave "Device not found" -> now says the device was removed mid-push
- Verified safe: 10 concurrent edits to one device give unique versions 1-10, controller == device

## Notes for Day 5
- The real gRPC client must map EVERY gRPC failure (timeout, refused, DNS) to `DeviceUnreachableError`, or the API returns 500.
- Proto fields must distinguish "cleared" from "unset" (use `optional` fields) because `null` now means clear.

## Not done here
- Real gRPC (Day 5), automatic re-push on recovery (Day 6), echo monitoring (Day 8)

## Verify
    cd controller && source ../.venv/bin/activate && python -m pytest -q      # 68 passed
    docker compose up --build -d     # then open http://localhost:8000/docs
    curl -X POST localhost:8000/api/devices -H 'Content-Type: application/json' -d '{"management_ip":"172.28.0.11"}'
    curl -X PUT localhost:8000/api/devices/1/config -H 'Content-Type: application/json' -d '{"ssid":"Corp","vlan_id":10}'
