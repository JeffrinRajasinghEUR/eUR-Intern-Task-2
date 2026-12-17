# Module: React frontend

**Status:** Done

## What it is
The web UI for the WLAN controller, built with React 19, Vite, and Axios, and served in Docker by `nginx` on port `3000`. The browser talks exclusively to the same-origin `nginx` reverse proxy (`/api/` and `/healthz` -> `controller:8000`) and never contacts devices directly.

## Structure
| Path | Responsibility |
|---|---|
| `frontend/src/services/api.js` | Single Axios HTTP client (`ApiError`, `normalizeApiError`, `mapFieldErrors`) |
| `frontend/src/services/configHelpers.js` | Minimal-diff config builder (`buildConfigPatch`), form conversion, hash route parser |
| `frontend/src/components/Layout.jsx` | Top navigation bar, `/healthz` pill, 5 s auto-refresh toggle, manual Refresh |
| `frontend/src/components/StatusBadge.jsx` | Health (`ONLINE`/`OFFLINE`/`UNKNOWN`) and sync (`SYNCED`/`OUT_OF_SYNC`/`DEVICE_UNREACHABLE`) badges |
| `frontend/src/components/ToastBanner.jsx` | Success, warning (`delivered: false`), and error notification banner |
| `frontend/src/components/OnboardModal.jsx` | Add-by-IP modal with field-level validation and gRPC error display |
| `frontend/src/components/EditDeviceModal.jsx` | Quick edit of descriptive fields (`management_ip` read-only) |
| `frontend/src/components/ConfirmModal.jsx` | Confirmation dialog for destructive device deletion |
| `frontend/src/components/ConfigForm.jsx` | 6-field config editor (`management_ip` / `device_id` immutable, sends only diffs + `null` clears) |
| `frontend/src/pages/DashboardPage.jsx` | Summary cards (`/api/summary`) and fleet health overview |
| `frontend/src/pages/DevicesPage.jsx` | Search + health/sync filters, onboard, edit, and confirmed delete |
| `frontend/src/pages/DeviceDetailPage.jsx` | Config form, desired vs live device copy table, and newest-first status history |
| `frontend/Dockerfile`, `frontend/nginx.conf` | Multi-stage Node 22 build -> `nginx:1.27-alpine` proxying `/api/` and `/healthz` |

## Tests (frontend: 11)
- `frontend/src/tests/api.test.js`: endpoint paths, query params, `{error, message, details}` field mapping, network errors.
- `frontend/src/tests/configHelpers.test.js`: diff-only updates, empty-to-`null` clearing, hash routing.
- `frontend/src/tests/components.test.jsx`: SSR rendering of `DashboardPage`, `DevicesPage`, `ConfigForm` (immutable IP + field errors), `StatusBadge`, `ToastBanner`, and modals.
- Mutation-checked: breaking empty-to-`null` clearing causes 2 `configHelpers` tests to fail.

## Run
    cd frontend && npm test && npm run lint && npm run build
    docker compose up --build -d
    open http://localhost:3000
