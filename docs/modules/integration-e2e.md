# Module: Compose integration, end-to-end verification, docs

**Status:** Done

## What it is
Clean-clone Docker Compose verification, a full 18-step end-to-end automated test suite (`tests/e2e/test_stack_e2e.py`), final `README.md`, and `docs/demo.md`.

## End-to-end coverage (`tests/e2e/test_stack_e2e.py`)
Runs against a fresh `docker compose down -v` and `docker compose up --build -d` stack with no `.env` file, driving all API calls through `nginx` at `http://localhost:3000`:
1. Verifies React UI (`/`), `/healthz` proxy, and all 5 AP containers `(healthy)`.
2. Onboards `172.28.0.11`–`.15`; verifies `502 device_unreachable` on `.99` and `409 conflict` on duplicate IP.
3. Updates `AP-002` config via REST and verifies both `controller.db` and `ap-002`'s `/data/device.db` match while `ap-004` stays at version 0.
4. Verifies `422` on attempts to mutate `management_ip`.
5. Observes periodic `Echo` logs in `controller` and `ap-001`.
6. Stops `ap-003`, stages a config change while stopped (`DEVICE_UNREACHABLE`), waits for 2 missed echoes (`OFFLINE`), restarts `ap-003`, verifies `ONLINE` + automatic reconciliation into `ap-003`'s `/data/device.db`, and verifies newest-first status history (`ONLINE → OFFLINE → ONLINE`).
7. Restarts all containers (`docker compose restart`) and confirms data persists.

## Run
    .venv/bin/python -m pytest tests/e2e -v
