# HANDOFF: Network Device Controller and Monitoring Application

Handoff for the next engineer / AI coding agent (Antigravity). Read this top to bottom once, then use it as the
reference. Everything below was verified against the repository on 2026-12-16 unless marked **UNVERIFIED**.

---

## 1. Where we are (TL;DR)

A simplified cloud-managed WLAN controller: React UI -> FastAPI controller -> gRPC/Protobuf -> 5 simulated
access-point containers, SQLite everywhere, Docker Compose.

Work is organised by **module** (the user dislikes a day-by-day plan; do not reintroduce "Day N" framing).

| # | Module | Status |
|---|--------|--------|
| 1 | Controller foundation: settings, logging, SQLite models, volume | **Done, tested** |
| 2 | Controller REST API: validation, services, repository, errors | **Done, tested** |
| 3 | Device service: `device.proto`, device SQLite, gRPC server, 5 containers | **Done, tested** |
| 4 | Real gRPC client in the controller, real onboarding and config push | **Done, tested** |
| 5 | Configuration sync + automatic reconciliation | **Done, tested** |
| 6 | Health monitoring: echo every 60 s, online/offline, history | **Done, tested** |
| 7 | React frontend (+ nginx container) | **Done, tested** |
| **8** | **Compose integration, end-to-end tests, final docs, demo** | **NEXT** |

Tests: **controller 109 passed, device 35 passed, frontend 11 passed** (run separately, see section 4).
Docker: all 7 containers (`frontend`, `controller`, `ap-001`–`ap-005`) running and healthy at `:3000` / `:8000`;
databases are in a pristine state (0 registered devices, every device at config version 0).

**Git state (important):** Modules 1–7 committed on `main`. The user performs `git push` themselves
(HTTPS token); never push without being asked and never rewrite pushed history.

---

## 2. The assignment (source of truth)

Task 2 from the user's team leader. Hard requirements:

- React UI (onboard by IP, list, config CRUD, online/offline, sync status, add/edit/delete). Talks to the controller
  **only via REST**, never to devices.
- Controller (FastAPI, Docker): REST API, gRPC client, SQLite, **background monitoring**, **config synchronisation**.
- 5 simulated devices, **one image**, identity from `DEVICE_ID` env var, static IPs on a dedicated bridge network,
  gRPC server, local SQLite, named volumes.
- **All controller-to-device traffic is gRPC + Protobuf.** `proto/device.proto` only is committed; stubs are
  generated at build time and never committed.
- Echo every **60 s** (configurable), **5 s** timeout (configurable), **offline after 2 consecutive failures**,
  status changes recorded with timestamps (no redundant history rows).
- Config fields: device name, MAC, SSID, VLAN, location, device type. **Management IP is immutable after onboarding.**
- Duplicate IP or `DEVICE_ID` -> **409**. Unreachable IP at onboarding -> clean JSON error, not a crash or UI hang.
- If a push fails: keep the desired config, mark the device out of sync. When the device next answers an echo the
  controller **automatically re-pushes** and clears the state if the device acknowledges.
- No hardcoded IPs/ports/intervals (env vars), structured logging, layered code (routes / services / repository /
  gRPC) because **Task 3 will refactor this to MVC**.
- Tests: unit (CRUD, validation), integration (gRPC, health monitoring), end-to-end.
- `docker compose up --build` must start everything. README with setup, architecture, known limitations.
- Clean, incremental Git history is evaluated.

### Final demonstration (acceptance checklist)

| # | Step | Status |
|---|------|--------|
| 1 | Launch controller, UI, five devices | **Done** (`frontend` :3000 + `controller` :8000 + 5 devices healthy) |
| 2 | Onboard all five by IP | **Done via REST + UI built**; E2E check in module 8 |
| 3 | Nonexistent IP fails gracefully | **Done** (502 in ~3 s; UI modal shows error) |
| 4 | Duplicate onboarding -> 409 | **Done** |
| 5 | Device info visible in controller SQLite | **Done** (verified with `docker exec`) |
| 6 | Configure SSID/VLAN via React | **Done** (UI form + REST wired; E2E walkthrough in module 8) |
| 7 | Config reaches the correct device via gRPC | **Done** (verified: only the target changed) |
| 8 | Persisted in both SQLite DBs | **Done** (verified) |
| 9 | Versions and sync status | **Done** (`DeviceService.reconcile` + drift detection + echo trigger) |
| 10 | Observe periodic Echo | **Implemented** (`HealthMonitor` + INFO echo logs); verify live with `docker compose up --build` |
| 11-12 | Stop a device; OFFLINE after 2 failed checks | **Done** (verified in unit + real-device subprocess tests); live Compose check pending |
| 13-15 | Restart; back ONLINE; auto re-sync | **Done** (verified in unit + real-device subprocess tests); live Compose check pending |
| 16 | Inspect status history | **Done** (transitions recorded on ONLINE/OFFLINE changes without duplicates) |
| 17 | Data persists across restarts | **Done** for both sides (verified) |
| 18 | Clean Git history | In progress |

---

## 3. Architecture

```
Browser --REST/JSON--> [nginx :3000 (module 7)] --/api--> FastAPI controller :8000
                                                              |  SQLite (desired state, health, history)
                                                              |  gRPC client (grpc.aio, one channel per call)
                                                              v
                       ap-001 .11 | ap-002 .12 | ap-003 .13 | ap-004 .14 | ap-005 .15   (gRPC :50051, HTTP/2)
                       each: gRPC server + its own SQLite on its own named volume
all on one bridge network `netctl` 172.28.0.0/24 (controller gets .2 dynamically, devices are static)
```

Controller layering (keep it; this is the MVC starting point):

```
api/ (routes: HTTP only)  ->  services/ (business rules)  ->  repositories/ (the only SQL)  ->  models/ (ORM)
                                   |-> grpc_client/ (DeviceClient interface: fake | real gRPC)
schemas/ (Pydantic validation + response shapes)   core/ (settings, logging, errors, locks)
```

**Desired vs applied** is the central idea. Controller DB = desired config. Device DB = applied config. They are
compared by `config_version` (desired, in `device_configurations`) vs `devices.applied_config_version` (controller's
cache of the last version the device acknowledged). Never assume "saved on the controller" means "on the device".

---

## 4. Environment, run, verify

Host: macOS (Apple silicon). Python **3.13**, Node **26**, Docker Desktop (Compose v5). Local venv at `.venv`
(git-ignored) built from `requirements-dev.txt`.

```bash
cd "<repo root>"
python3.13 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
cd frontend && npm install && cd ..

# tests: run each service's suite SEPARATELY (both packages are named `app`, they cannot share one pytest process)
(cd controller && python -m pytest -q)     # 90 passed
(cd device && python -m pytest -q)         # 35 passed
# stubs are generated automatically by the tests' conftest; manual: sh scripts/gen_protos.sh controller/app/generated

docker compose up --build -d && docker compose ps     # 5 devices must say (healthy)
open http://localhost:8000/docs                       # Swagger
docker compose logs -f controller                     # also: docker logs -f ap-001
docker compose down -v                                # -v also deletes all data volumes (resets everything)
```

Manual gRPC probe (call any device by hand, from inside the Docker network):

```bash
docker exec ap-001 python -m app.probe 172.28.0.12 info
docker exec ap-001 python -m app.probe 172.28.0.12 get
docker exec ap-001 python -m app.probe 172.28.0.12 apply --version 5 --set ssid=Lab --set vlan_id=20
docker exec ap-002 python -c "import sqlite3;print(sqlite3.connect('/data/device.db').execute('select * from applied_config').fetchall())"
docker exec controller python -c "import sqlite3;print(sqlite3.connect('/data/controller.db').execute('select * from devices').fetchall())"
```

Environment variables (see `.env.example`; every value has a default in code and in `docker-compose.yml`):
`NETWORK_SUBNET`, `DEVICE_IP_BASE`, `CONTROLLER_PORT`, `CONTROLLER_DB_PATH`, `LOG_LEVEL`, `DEVICE_CLIENT` (`grpc`
default, `fake` for dev/tests), `DEVICE_GRPC_PORT`, `ECHO_INTERVAL_SECONDS` (60), `ECHO_TIMEOUT_SECONDS` (5),
`GRPC_CONNECT_TIMEOUT_SECONDS` (5, deadline for info/apply/get RPCs), `OFFLINE_AFTER_FAILURES` (2). Device-only:
`DEVICE_ID` (required), `DEVICE_DB_PATH`, `DEVICE_MODEL`, `DEVICE_FIRMWARE`, `DEVICE_MAC`, `GRPC_MAX_WORKERS`.
`ECHO_INTERVAL_SECONDS`, `ECHO_TIMEOUT_SECONDS` and `OFFLINE_AFTER_FAILURES` are consumed by `HealthMonitor` and
passed through `docker-compose.yml`.

---

## 5. Contracts

### 5.1 `proto/device.proto` (package `netctl.device.v1`, service `DeviceService`)

| RPC | Request | Response |
|-----|---------|----------|
| `GetDeviceInfo` | empty | `device_id, model, firmware_version, uptime_seconds, config_version, config` |
| `ApplyConfiguration` | `config_version, config` | `status (AckStatus), applied_version, message` |
| `GetConfiguration` | empty | `config_version, config, last_updated` |
| `Echo` | `message, sent_at` | `message (echoed), device_id, config_version, received_at` |

`DeviceConfig` = `optional` fields: `device_name, mac_address, ssid, vlan_id (int32), location, device_type`.
`optional` matters: an **absent field means "not set / cleared"**. A push always carries the **complete** config
(full replace). `AckStatus`: `APPLIED`, `ALREADY_APPLIED` (same version: no-op), `STALE_VERSION` (older than the
device holds: rejected), `INVALID_CONFIG` (device-side validation failed: rejected).

Device rules: version `>` held -> apply atomically; `==` -> `ALREADY_APPLIED`; `<` -> `STALE_VERSION`.
Device validates independently: VLAN 1-4094, SSID 1-32, name 1-64, location 1-128, MAC `aa:bb:cc:dd:ee:ff`
(**lowercase** canonical), device type in `{access-point, switch, router, gateway}`.

Generated Python stubs go to `<service>/app/generated/` via `scripts/gen_protos.sh` (git-ignored, created at image
build and by the tests). The script rewrites protoc's absolute import to a package-relative one.

### 5.2 REST API (all implemented and tested)

| Method | Path | Success | Errors |
|--------|------|---------|--------|
| GET | `/healthz` | 200 | |
| GET | `/api/devices?health_status=&sync_status=&search=` | 200 list | 422 bad enum |
| POST | `/api/devices` `{management_ip, grpc_port?}` | 201 | 409 dup IP/ID, 422 invalid IP / extra fields, 502 `device_unreachable`, 502 `invalid_device_response` |
| GET | `/api/devices/{id}` | 200 | 404 |
| PUT | `/api/devices/{id}` (name, location, type) | 200 device | 404, 422 |
| DELETE | `/api/devices/{id}` | 204 | 404 |
| GET | `/api/devices/{id}/config` | 200 desired + live | 404 |
| PUT | `/api/devices/{id}/config` (any of the six fields) | 200 `ConfigUpdateOut` | 404, 422 |
| GET | `/api/devices/{id}/history?limit=&offset=` | 200 newest first | 404, 422 |
| GET | `/api/summary` | 200 | |

`{id}` is the controller's integer primary key, **not** the `AP-001` string (`device_id`).

Error body everywhere: `{"error": "<code>", "message": "<text>", "details": [{"field","message"}]?}`.
Codes: `validation_error` 422, `not_found` 404, `conflict` 409, `device_unreachable` 502,
`invalid_device_response` 502, `internal_error` 500.

Update semantics: **omitted field = unchanged; explicit `null` = clear the field**; empty body -> 422. Sending
`management_ip` or `device_id` to either PUT -> 422 "immutable". MAC is normalised to lowercase colon form.
A **failed push is not an HTTP error**: the response is 200 with `delivered:false` and `sync_status`
`DEVICE_UNREACHABLE` (no response / refused) or `OUT_OF_SYNC` (device rejected or errored), desired config kept.
`PUT` with unchanged values does not bump the version and does not push.

Response shapes: `DeviceOut` {id, device_id, management_ip, grpc_port, model, firmware_version, health_status,
sync_status, desired_config_version, applied_config_version, last_seen, created_at, updated_at,
configuration{device_name, mac_address, ssid, vlan_id, location, device_type}}.
`ConfigOut` {id, desired, desired_version, applied_version, sync_status, device_reachable, live{...,version}|null}.
`ConfigUpdateOut` {id, desired, desired_version, applied_version, sync_status, delivered, message}.
`SummaryOut` {total, online, offline, unknown, synced, out_of_sync, device_unreachable}.
Timestamps are UTC ISO-8601 with `Z`.

### 5.3 Controller database (`controller/app/models/device.py`)

- `devices`: `id`, `device_id` UNIQUE, `management_ip` UNIQUE (**immutable: a SQLite trigger blocks changes**),
  `grpc_port`, `model`, `firmware_version`, `health_status` (UNKNOWN/ONLINE/OFFLINE), `sync_status`
  (SYNCED/OUT_OF_SYNC/DEVICE_UNREACHABLE), `consecutive_failures`, `applied_config_version`, `last_seen`,
  `created_at`, `updated_at`.
- `device_configurations` (1:1, FK `device_pk` CASCADE): `desired_device_name/mac_address/ssid/vlan_id/location/
  device_type`, `config_version` (monotonic), `updated_at`.
- `device_status_history` (FK `device_pk` CASCADE, indexed): `previous_status`, `current_status`, `timestamp`,
  `details`. Rows only on a **change** (`services/status.py::apply_health_status`).
- Enum columns have CHECK constraints; VLAN 1-4094, port range and non-negative counters are CHECKed.
- `UTCDateTime` custom type: stores UTC, returns tz-aware datetimes, **rejects naive datetimes**.
- FK column is deliberately `device_pk` (not `device_id`) to avoid clashing with the `AP-001` identity string.
- **No migrations.** `create_all()` creates missing tables only. After any schema change: delete the local DB file
  and/or `docker compose down -v`.

### 5.4 Device database (`device/app/database.py`)

Two single-row tables (`CHECK id = 1`): `device_identity` (device_id, model, firmware_version, created_at) and
`applied_config` (config_version, the six fields, updated_at). Each call opens a short-lived connection; writes are
one `BEGIN IMMEDIATE` transaction; `apply_if_newer` is an atomic compare-and-set on the version. First boot seeds
version 0 with defaults (name = DEVICE_ID, MAC derived from DEVICE_ID, SSID `Default-SSID`, VLAN 1, type
`access-point`); later boots never reset. If the volume's identity differs from `DEVICE_ID` the container **refuses
to start** (exit 3).

---

## 6. Key design decisions and invariants (do not break without a reason)

1. **Desired config is saved and committed BEFORE the push**, with `sync_status=OUT_OF_SYNC`; the push happens with
   **no DB transaction open**; a third short transaction records the outcome (`DeviceService.update_config`). A crash
   mid-push therefore leaves a correct "needs sync" state for reconciliation.
2. **DB work runs in a worker thread** (`run_in_threadpool`, sync SQLAlchemy); the network work is async. Do not
   call sync DB code directly from an `async def`.
3. **Per-device `asyncio.Lock`** (`core/locks.py::device_lock`) serialises config pushes. Reconciliation (module 5)
   **must take the same lock**. A 10-way concurrent-edit test proves unique versions and controller == device.
4. **One short-lived gRPC channel per call** (`GrpcDeviceClient`) so a restarted device is noticed immediately
   instead of waiting out gRPC's reconnect back-off. Every RPC has a deadline.
5. **Error translation boundary:** gRPC `UNAVAILABLE` and `DEADLINE_EXCEEDED` -> `DeviceUnreachableError`; any other
   gRPC error -> `DeviceProtocolError`. Services never import grpc. **A stopped container shows up as
   `DEADLINE_EXCEEDED`, not `UNAVAILABLE`** (packets are dropped), so both must mean "unreachable".
6. **Onboarding adopts the device's current config and version** (desired == applied), so re-onboarding a device
   that already has config is safe and shows `SYNCED`.
7. `Echo` returns the device's `config_version` so drift can be detected without an extra RPC.
8. **Fake client** (`grpc_client/fake.py`, `DEVICE_CLIENT=fake`) mirrors device semantics (idempotent, stale, can
   simulate outages and rejected pushes). Unit/API tests use it via FastAPI dependency overrides; contract tests use
   the real device program instead.
9. Two layers of integrity on purpose (service checks give friendly errors, DB constraints are the safety net).
10. Device-side stubs and controller-side stubs are generated separately from the same `.proto`.
11. Echo calls from the container's own `HEALTHCHECK` use message `"healthcheck"` and log at DEBUG; real controller
    echoes (`"controller-echo"`) log at INFO, so `docker logs ap-001` shows genuine periodic echoes for the demo.
12. Frontend plan: nginx container serves the build and proxies `/api` and `/healthz` to `controller:8000`
    (same-origin, no CORS, no baked-in URL). The browser only talks to `localhost:3000`.

---

## 7. Repository map

```
proto/device.proto                    shared contract (the only proto file)
scripts/gen_protos.sh                 stub generator (Dockerfiles + tests)
controller/app/{api,services,repositories,schemas,models,database,grpc_client,core}/ , main.py
controller/tests/                     90 tests: models, API (fake client), concurrency, gRPC client, contract vs real device
controller/scripts/seed_sample_data.py   fake rows in a LOCAL db for manual inspection
device/app/{config,database,device_service,grpc_server,main,healthcheck,probe,logging_setup}.py
device/tests/                         35 tests: DB, logic, real in-process gRPC server
frontend/                             untouched Vite + React scaffold (demo App.jsx), axios + vitest installed
docker-compose.yml  .env.example  .dockerignore  .gitignore  README.md  requirements-dev.txt
docs/daily/Day1-3.md  docs/modules/{device-service,grpc-client}.md   progress notes (keep adding docs/modules/*.md)
```

---

## 8. Remaining work (specs)

For each module: build it, write tests alongside, verify against the running containers, then write
`docs/modules/<name>.md`, update the README module table, and commit in small steps.

### Module 5: Configuration sync and reconciliation

Goal: out-of-sync devices heal automatically; no duplicate pushes; safe across device restarts.

- Add a `ReconciliationService` (or a method on `DeviceService`) `reconcile(device_pk)`: under `device_lock`, reload
  the device; if `desired_version == applied_config_version` and `sync_status == SYNCED` -> **do nothing**
  (no duplicate pushes); otherwise push the desired payload and record the outcome with the **same logic** as
  `update_config`. **Refactor the push + record-outcome code out of `update_config` into one shared helper**; do not
  copy it.
- Drift detection (used by the monitor): given an echo result, if `echo.config_version != desired_version` treat as
  out of sync even if the controller thought it was synced (e.g. device volume wiped, version lower) -> mark
  `OUT_OF_SYNC` and push.
- Outcome handling identical to today: ack success + exact version -> `SYNCED`, `applied_config_version` updated;
  unreachable -> `DEVICE_UNREACHABLE`; rejected/stale/protocol error -> `OUT_OF_SYNC` with the reason logged.
- Idempotency makes restarts safe: the device answers `ALREADY_APPLIED` if it already took the version. A device
  that restarts mid-push simply gets re-pushed on the next echo.
- The message currently returned on an unreachable push ("It will be pushed when the device is back") becomes true
  only after this module + module 6.
- Tests: unit with the fake client (unreachable -> recover -> reconcile pushes exactly once; already synced -> no
  push; drift detected; rejected push stays OUT_OF_SYNC and is retried; two concurrent reconciles push once);
  contract test with the real device subprocess (push while stopped, restart, reconcile, verify device DB).
- Manual verification to demonstrate: `docker stop ap-003`, PUT config, `docker start ap-003`, observe automatic
  convergence (needs module 6's trigger, or call `reconcile` from a temporary hook while developing).

### Module 6: Health monitoring

- A lifecycle-managed background task started in `main.py`'s `lifespan` and **cancelled and awaited on shutdown**
  (no stray infinite tasks). Run one cycle immediately at startup, then every `ECHO_INTERVAL_SECONDS` (schedule by
  monotonic deadline so cycles do not drift).
- Each cycle: load devices (threadpool), `asyncio.gather` an `Echo` per device with `ECHO_TIMEOUT_SECONDS`,
  `return_exceptions=True`; **one failing device must never stop the others**; a failure inside the loop must be
  logged and not kill the task.
- Per device: success -> `consecutive_failures = 0`, `last_seen = now`, `apply_health_status(ONLINE)` (history only
  on change), then trigger reconciliation if out of sync or version drift. Failure -> `consecutive_failures += 1`;
  at `>= OFFLINE_AFTER_FAILURES` (default 2) -> `apply_health_status(OFFLINE)`. One failure must **not** flip
  the status. A later success restores ONLINE and resets the counter.
- Put the counting/transition rule in a pure, unit-testable function next to `services/status.py`.
- Open decision for the implementer: when a device goes OFFLINE, leave a fully `SYNCED` device as `SYNCED`
  (nothing is pending) and only use `DEVICE_UNREACHABLE` when a push failed. Recommended; confirm with the user.
- Log each echo result at INFO (device_id, outcome, config_version): the demo step "observe periodic echo" is
  `docker compose logs -f controller` plus `docker logs -f ap-00X`.
- Pass `ECHO_INTERVAL_SECONDS`, `ECHO_TIMEOUT_SECONDS`, `OFFLINE_AFTER_FAILURES` through `docker-compose.yml`.
- Tests: transition rule (1 failure stays ONLINE, 2 -> OFFLINE, recovery, no duplicate history); monitor cycle with
  the fake client and a tiny interval; failure isolation; cancellation on shutdown; integration with the real
  device subprocess (stop -> 2 cycles -> OFFLINE; restart -> ONLINE -> reconciled).
- Keep REST requests responsive while a cycle runs (an unreachable device costs up to 5 s per echo, concurrently).

### Module 7: React frontend

- Replace the Vite demo (`App.jsx`, `App.css`, assets). JavaScript, Vite, modern CSS, axios (already installed).
- Structure: `src/services/api.js` (all HTTP; the only place that knows URLs), `src/pages/`, `src/components/`.
- Pages: **Dashboard** (summary counts: total, online, offline, synced, out of sync, unreachable + health overview),
  **Devices** (table with search and health/sync filters, add-by-IP dialog, edit, delete **with confirmation**),
  **Device detail** (config form for the six fields with **management IP read-only**, desired vs applied version,
  sync state, last seen, status history).
- UX: loading states, clear error messages from the `{error,message,details}` body (map `details[].field` to form
  fields), success notifications, periodic auto-refresh (e.g. 5-10 s), responsive layout, enterprise look; no
  decorative excess. Show `delivered:false` pushes as a warning, not an error (the config WAS saved).
- Send only changed fields in `PUT .../config`; send `null` to clear a field.
- Docker: multi-stage `frontend/Dockerfile` (node build -> nginx), nginx proxies `/api/` and `/healthz` to
  `controller:8000`, compose service `frontend` publishing `3000:80`, `depends_on: controller`.
- Tests: vitest for the api service and key components.
- The UI never talks to a device or to a Docker-internal hostname directly.

### Module 8: Integration, end-to-end tests, docs, demo

- `docker compose up --build` from a clean clone (no `.env`) must work; verify with `docker compose down -v` first.
- An end-to-end script/test (Python, against the running stack through `localhost` plus the `docker` CLI for
  stop/start/exec) covering the 18-step checklist in section 2.
- README: architecture overview, setup, run/stop/inspect commands, API summary, testing, **known limitations**
  (no migrations, insecure gRPC without TLS, no auth, SQLite single writer, macOS cannot reach container IPs
  directly, fake client exists for tests), troubleshooting.
- A short demo script (`docs/demo.md`) in the order of the acceptance checklist.
- Final review of the commit history; update `docs/` and this file or replace it with the final README.

---

## 9. Conventions and working agreements (follow these)

**Code:** type hints, small modules, no business logic in routes, no SQL outside repositories, no grpc imports
outside `grpc_client/`, no hardcoded IPs/ports/intervals (env-driven settings), structured JSON logging, explicit
error handling (never swallow errors silently). Prefer the existing patterns over new abstractions.

**Tests:** write them **with** each piece (unit tests alongside code; integration when both sides exist; E2E last).
Prove tests can fail: break the code on purpose once and confirm a test goes red, then restore. Never claim a
feature is done without running it. Report failures honestly with output.

**Git:** small conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`), one logical change each. Never
commit `.env`, `*.db`, `.venv`, `node_modules`, `*_pb2*.py`, `generated/`. Never backdate commits. The first two
existing commits are coarse ("Day N completed"); do not rewrite them. Do not push; the user does.

**Working with the user** (a third-year CS student learning gRPC/distributed systems who must explain this
architecture in a live demo): work **module by module**, explain concepts in plain language with a short analogy
before/while implementing, keep summaries concise and honest (what was verified vs not), give copy-pasteable
verification commands, and ask before destructive or outward-facing actions. They dislike ceremony and day-wise
planning. Surface real design decisions briefly with a recommendation; do not over-ask.

---

## 10. Gotchas (each cost time once)

- **Two Python packages are both named `app`** (controller and device). Run each pytest suite from its own folder;
  the controller's contract tests launch the device as a **subprocess** (`cwd=device/`) for this reason.
- **macOS cannot reach `172.28.x.x`** (containers live inside Docker Desktop's VM). Reach devices with
  `docker exec ... app.probe`, or via the controller. The controller reaches them fine.
- Docker Desktop must be running (`open -a Docker`). If `docker` is not on PATH:
  `export PATH="$PATH:/Applications/Docker.app/Contents/Resources/bin"`.
- `docker compose down -v` deletes **all** named volumes (controller + 5 devices); device config resets to version 0.
- A schema change needs the DB file / volume deleted (no migrations).
- gRPC unreachable is `DEADLINE_EXCEEDED` for a stopped container (see 6.5). A closed port on localhost is
  `UNAVAILABLE`.
- Protobuf JSON (`MessageToDict`) hides zero values unless `always_print_fields_with_no_presence=True` (the probe
  tool sets it). Do not conclude "field missing" from a hidden `0`.
- `StrictInt` is used for VLAN/port so JSON `true` or `"10"` is rejected.
- The repository method is `find_all`, not `list` (a method named `list` shadows the builtin in the class body).
- macOS `sed -i` needs `-i ''`; scripts use `sed -i.bak` for portability.
- The seed script (`controller/scripts/seed_sample_data.py`) writes **fake** rows to the local
  `controller/data/controller.db` (git-ignored); it never touches the Docker volume.
- This FastAPI version nests included routers, so listing `app.routes` does not show the endpoints; test with
  requests or read `/openapi.json`.
- `uvicorn` runs `app.main:app`; `main.py` currently runs `init_db()` in `lifespan`.

---

## 11. Known limitations (carry into the final README)

No migrations (Alembic out of scope); gRPC is plaintext (no TLS/auth); no authentication on the REST API; SQLite
single-writer; one short-lived channel per call (fine for five devices); fake client exists only for tests/dev;
simulated devices implement the management plane only (no Wi-Fi behaviour).

---

## 12. Suggested commits for the current uncommitted work

```bash
git add proto scripts .dockerignore
git commit -m "feat: add shared device.proto and stub generation script"
git add device/app device/Dockerfile
git commit -m "feat: add simulated device with SQLite storage and gRPC server"
git add device/tests device/pytest.ini
git commit -m "test: add device unit and gRPC integration tests"
git add controller/app/grpc_client controller/app/core controller/app/services controller/Dockerfile
git commit -m "feat: add real gRPC device client with error translation"
git add controller/tests
git commit -m "test: add gRPC client, contract and error-handling tests"
git add .env.example docker-compose.yml README.md docs HANDOFF.md
git commit -m "feat: deploy five device containers, switch controller to gRPC, add docs"
git status --short   # must be clean; then the user pushes
```

---

## 13. Definition of done

All 18 acceptance steps in section 2 demonstrated against `docker compose up --build`; controller and device suites
green plus an end-to-end run; README complete with known limitations; clean incremental Git history; every module
note in `docs/modules/` up to date.
