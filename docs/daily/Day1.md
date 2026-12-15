# Day 1 - Repository, structure and development environment

**Date:** 2026-12-14/15  **Status:** Done

## Done
- [x] Git repository initialised, first commit pushed to GitHub (`main`)
- [x] Project structure: `proto/`, `controller/app/{api,services,grpc_client,models,schemas,database,core}`, `device/app`, `frontend/`, `docs/`
- [x] `.gitignore` (venv, node_modules, `*.db`, `.env`, generated `*_pb2*.py`)
- [x] `.env.example` with configurable subnet, ports, echo interval/timeout
- [x] Python 3.13 virtualenv with pinned dependencies (FastAPI, SQLAlchemy, grpcio, pytest, ...)
- [x] React + Vite frontend scaffolded; axios and vitest installed
- [x] Docker Desktop installed and verified (`docker run hello-world`)
- [x] gRPC stub generation verified with `grpc_tools.protoc`
- [x] Controller Dockerfile, `.dockerignore`, `docker-compose.yml` (bridge network `netctl`, subnet 172.28.0.0/24)
- [x] Placeholder FastAPI app: `GET /healthz` verified from the host through the container

## Deferred / still to do
- [ ] Device image (Day 4), frontend image (Day 7), full integration (Day 9)
- [ ] Placeholder `proto/device.proto` (Day 4)

## Decisions
- Develop locally in a venv first; containerise each service as it is built.
- Frontend will be served by nginx and proxy `/api` to the controller.
- Controller uses `grpc.aio` and synchronous SQLAlchemy.
- Repo root is `Task 2/` (no nested project folder).

## Verify
    source .venv/bin/activate && pip list | grep -i -E "fastapi|grpcio|sqlalchemy"
    docker --version && docker compose version

## Docker commands used
    docker compose up --build -d      # build and start in background
    docker compose ps                 # status
    docker compose logs -f controller # live logs
    curl localhost:8000/healthz       # {"status":"ok"}
    docker compose down               # stop and remove containers + network
