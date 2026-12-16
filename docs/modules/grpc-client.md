# Module: gRPC client and real onboarding

**Status:** Done

## What it is
The controller's side of `proto/device.proto`. `GrpcDeviceClient` implements the same
`DeviceClient` interface the fake client did, so the services needed almost no change:
onboarding and configuration pushes now travel over real gRPC to the real containers.

## Design
- `grpc.aio`: awaited calls, so many devices can be contacted concurrently without blocking FastAPI.
- One short-lived channel per call: no channel stuck in gRPC reconnect back-off after a device restart.
- Every RPC has a deadline (`GRPC_CONNECT_TIMEOUT_SECONDS` for info/apply/get, `ECHO_TIMEOUT_SECONDS` for echo).
- Errors are translated, so services never see grpc types:
  `UNAVAILABLE` / `DEADLINE_EXCEEDED` -> `DeviceUnreachableError`; anything else -> `DeviceProtocolError`.
- Ack mapping: `APPLIED` and `ALREADY_APPLIED` = success; `STALE_VERSION` and `INVALID_CONFIG` = not delivered.
- `None` fields are omitted from the message, which the device reads as "cleared".
- Stubs for the controller are generated at image build (`controller/app/generated`, git-ignored).
- `DEVICE_CLIENT=grpc` is now the default; `fake` stays available for dev/tests.

## Behaviour through the REST API (verified against the five real containers)
| Action | Result |
|---|---|
| Onboard 172.28.0.11-.15 | 201; identity/model read from the device over gRPC |
| Same IP again | 409 |
| Nonexistent IP | 502 `device_unreachable` in ~3 s |
| PUT config on AP-002 | `SYNCED`, versions 1/1; present in AP-002's SQLite, AP-004 untouched |
| GET config | desired (controller) + live copy (device) |
| Device stopped, PUT config | 200, `DEVICE_UNREACHABLE`, desired config kept, answers in ~5 s |
| Device restarted | still `DEVICE_UNREACHABLE` until the reconcile module re-pushes |
| Non-network gRPC failure (e.g. INTERNAL) | onboarding: 502 `invalid_device_response`; push: `OUT_OF_SYNC` with reason |

## Tests (controller: 90)
- Scripted stand-in server: field mapping, ack mapping, deadline, concurrency, error translation.
- **Contract tests:** the real `device/app/main.py` runs as a subprocess and the real client talks to it
  (identity, round trip, idempotent/stale/invalid, cleared field, echo, stop/restart keeps data).
- Mutation-checked: breaking ack mapping, field omission or DEADLINE handling makes tests fail.

## Run
    cd controller && python -m pytest -q          # 90 passed
    docker compose up --build -d
    curl -X POST localhost:8000/api/devices -H 'Content-Type: application/json' -d '{"management_ip":"172.28.0.11"}'
