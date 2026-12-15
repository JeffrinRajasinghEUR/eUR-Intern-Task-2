# Network Device Controller and Monitoring Application

Simplified cloud-managed WLAN controller: React UI, FastAPI controller,
gRPC/Protobuf to five simulated devices, SQLite everywhere, Docker Compose.

## Progress

**Overall: 1 of 10 days done (~10%)** `[#---------]`

| Completed | Remaining |
|-----------|-----------|
| Day 1: repo, structure, dev environment, Docker + controller container running | Days 2-10: backend, gRPC, devices, config sync, UI, monitoring, Compose, E2E, demo |

Daily logs (done / to do per day) are in [docs/daily/](docs/daily/).

| Day | Focus | Status | Log |
|-----|-------|--------|-----|
| 1 | Repo, structure, environment | Done | [Day1](docs/daily/Day1.md) |
| 2 | FastAPI, SQLAlchemy, DB schema | Not started | [Day2](docs/daily/Day2.md) |
| 3 | REST CRUD, validation, unit tests (Milestone 1) | Not started | Day3 |
| 4 | Device containers, device SQLite, protobuf | Not started | Day4 |
| 5 | gRPC communication, onboarding | Not started | Day5 |
| 6 | Config push, sync, reconciliation | Not started | Day6 |
| 7 | React dashboard (Milestone 2) | Not started | Day7 |
| 8 | Echo monitoring, status history | Not started | Day8 |
| 9 | Docker Compose integration, tests | Not started | Day9 |
| 10 | End-to-end tests, docs, demo (Milestone 3) | Not started | Day10 |

## Local development setup
    python3.13 -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt
    cd frontend && npm install
