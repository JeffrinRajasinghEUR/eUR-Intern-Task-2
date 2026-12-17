# Module: Health monitoring

**Status:** Done

## What it is
A lifecycle-managed background monitor in the controller (`HealthMonitor`) that sends gRPC `Echo` requests to every registered device every `ECHO_INTERVAL_SECONDS` (default 60 s), tracks consecutive failures, transitions devices between `ONLINE` and `OFFLINE` with deduplicated status history, and automatically triggers `DeviceService.reconcile()` when a device recovers or reports version drift.

## Design
- **Pure transition rule:** `evaluate_echo_outcome` in `app/services/status.py` computes the next health state, failure count, and whether history should be recorded. One failed echo keeps the device `ONLINE` (`consecutive_failures = 1`); reaching `OFFLINE_AFTER_FAILURES` (default 2) transitions to `OFFLINE`; a subsequent success resets `consecutive_failures = 0` and restores `ONLINE`.
- **Sync status preservation:** Going `OFFLINE` leaves a fully `SYNCED` device as `SYNCED` (no pending changes); `DEVICE_UNREACHABLE` is reserved for failed configuration pushes.
- **Concurrent & failure-isolated:** `HealthMonitor.run_cycle()` loads device snapshots in a worker thread (`run_in_threadpool`), fans out `Echo` calls concurrently with `asyncio.gather(..., return_exceptions=True)` and `ECHO_TIMEOUT_SECONDS` (default 5 s), and isolates per-device DB/reconciliation errors so one failing device never blocks others or kills the loop.
- **Non-drift scheduling & clean shutdown:** `HealthMonitor.run_forever()` schedules cycles against a monotonic clock deadline, starts in FastAPI's `lifespan`, and is cancelled and awaited on shutdown.
- **Observability & config:** Each echo result logs at `INFO` with `device_id`, `status`, and `config_version`. `ECHO_INTERVAL_SECONDS`, `ECHO_TIMEOUT_SECONDS`, and `OFFLINE_AFTER_FAILURES` are passed through `docker-compose.yml`.

## Tests (controller: 109)
- **Transition unit tests (`tests/test_status.py`):** 1st failure stays `ONLINE`, 2nd flips to `OFFLINE`, 3rd adds no duplicate history, recovery resets failures, `UNKNOWN` handling.
- **Monitor & lifespan (`tests/test_health_monitor.py`):** periodic loop, 2-failure `OFFLINE` + recovery history, pending config & wiped-volume drift auto-reconciled on `Echo`, failure/timeout isolation across devices, REST responsiveness during slow echoes, `lifespan` start and clean task cancellation.
- **Real device integration (`tests/test_contract_real_device.py`):** real `device/app/main.py` subprocess stopped during config edit, stays `ONLINE` on 1st missed echo, flips `OFFLINE` on 2nd, returns `ONLINE` on restart and auto-pushes pending config to `device.db`.
- **Mutation-checked:** lowering the offline threshold to 1 causes 3 status/monitor tests to fail.

## Run
    cd controller && python -m pytest -q          # 109 passed
    cd device && python -m pytest -q              # 35 passed
    docker compose up --build -d
    docker compose logs -f controller             # observe periodic echoes
