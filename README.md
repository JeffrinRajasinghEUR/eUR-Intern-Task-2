# Network Device Controller and Monitoring Application

Simplified cloud-managed WLAN controller: React UI, FastAPI controller,
gRPC/Protobuf to five simulated devices, SQLite everywhere, Docker Compose.

## Progress

Built module by module. Detailed notes live in [docs/](docs/). Full project state, contracts and the plan for the remaining modules: [HANDOFF.md](HANDOFF.md).

| # | Module | Status |
|---|--------|--------|
| 1 | Controller foundation: settings, logging, SQLite models, Docker volume | Done ([log](docs/daily/Day2.md)) |
| 2 | Controller REST API: validation, services, repository, 68 tests | Done ([log](docs/daily/Day3.md)) |
| 3 | Device service: proto, device SQLite, gRPC server, 5 containers, 35 tests | Done ([notes](docs/modules/device-service.md)) |
| 4 | gRPC client in the controller and real device onboarding, 90 controller tests | Done ([notes](docs/modules/grpc-client.md)) |
| 5 | Configuration sync and automatic reconciliation, 100 controller tests | Done ([notes](docs/modules/reconciliation.md)) |
| 6 | Health monitoring: echo every 60s, online/offline, history, 109 controller tests | Done ([notes](docs/modules/health-monitoring.md)) |
| 7 | React frontend + nginx container, 11 vitest tests | Done ([notes](docs/modules/react-frontend.md)) |
| 8 | Compose integration, end-to-end tests, docs, demo | Next |

Foundations from the first phase: [Day 1 log](docs/daily/Day1.md).

## Local development setup
    python3.13 -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt
    cd frontend && npm install

## Run
    docker compose up --build -d        # frontend (:3000) + controller (:8000) + 5 devices
    docker compose ps                   # 5 devices report (healthy)
    open http://localhost:3000          # React dashboard
    docker compose logs -f controller   # live logs; also: docker logs ap-001
    docker compose down                 # stop (add -v to also delete the data volumes)

## Tests
    cd controller && python -m pytest -q   # 109 tests (includes contract tests against the real device program)
    cd device && python -m pytest -q       # 35 tests (stubs are generated automatically)
    cd frontend && npm test && npm run lint # 11 vitest tests + oxlint

## Known limitations
- **No database migrations.** Tables are created with `create_all()`, which does not alter existing tables.
  After a schema change, delete the database file (local) or the volume's `controller.db` (Docker).
  Alembic would solve this but is out of scope for this project.
- SQLite has no timezone support; the app stores UTC and restores `tzinfo=UTC` on read (`UTCDateTime`).
