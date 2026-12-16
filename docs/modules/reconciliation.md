# Module: Configuration sync and reconciliation

**Status:** Done

## What it is
Automatic healing and drift detection for device configuration. When a push failed earlier (device down or rejecting) or when an `Echo` reports a different `config_version` than the controller desires (for example after a wiped device volume), `DeviceService.reconcile` pushes the desired payload again and brings the device back in sync.

## Design
- **Shared push helper:** `DeviceService._push_and_record` is the single code path used by both `update_config` and `reconcile` — no duplicate push or outcome-recording logic.
- **Per-device lock:** `reconcile(pk, reported_version=None)` acquires `device_lock(pk)` (scoped per event loop in `core/locks.py`) so concurrent pushes and reconciles for the same device never race.
- **No duplicate pushes:** under the lock, if `desired_version == applied_config_version` and `sync_status == SYNCED`, `reconcile` returns `None` without touching the network.
- **Drift detection:** when `reported_version` from an `Echo` differs from `desired_version`, the controller logs a warning, marks the device `OUT_OF_SYNC` (updating `applied_config_version` to `reported_version`) in a short DB transaction before pushing, and then pushes the desired config.
- **Idempotency & error handling:** if the device already took the version (`ALREADY_APPLIED`), it confirms success and transitions to `SYNCED`; `DeviceUnreachableError` -> `DEVICE_UNREACHABLE`; `STALE_VERSION`, `INVALID_CONFIG`, or `DeviceProtocolError` -> `OUT_OF_SYNC` with the reason logged so the next cycle retries.

## Tests (controller: 100)
- **Unit (`tests/test_reconciliation.py`):** already-synced no-op, unreachable recovery in one push, idempotent `ALREADY_APPLIED` recovery, lower-version drift (wiped volume), higher-version drift (`STALE_VERSION` logged), rejected push retried to `SYNCED`, protocol error retried to `SYNCED`, concurrent `reconcile` calls push once, deleted-device safety.
- **Contract (`tests/test_contract_real_device.py`):** real `device/app/main.py` subprocess stopped during `update_config`, restarted, reconciled to `SYNCED`, verified in `device.db`; device DB deleted to simulate volume wipe, drift detected via `Echo` and reconciled back to desired config.
- **Mutation-checked:** disabling the drift check causes both drift tests in `tests/test_reconciliation.py` to fail.

## Run
    cd controller && python -m pytest -q          # 100 passed
    cd device && python -m pytest -q              # 35 passed
