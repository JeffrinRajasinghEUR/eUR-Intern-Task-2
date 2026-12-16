# Build context is the REPO ROOT (see docker-compose.yml), so this file can
# also reach ../proto/ when we add stub generation on Day 4.
FROM python:3.13-slim

# No .pyc files, and unbuffered logs so `docker compose logs` is live.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv

# Install dependencies first: this layer is cached until requirements change.
COPY controller/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code (changes often, so it comes after the dependency layer).
COPY controller/app ./app

# Generate gRPC stubs from the shared contract at build time (never committed).
COPY proto ./proto
COPY scripts/gen_protos.sh ./scripts/gen_protos.sh
RUN sh scripts/gen_protos.sh app/generated

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${CONTROLLER_PORT:-8000}"]
