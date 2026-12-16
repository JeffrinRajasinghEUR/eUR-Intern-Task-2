# Build context is the REPO ROOT (see docker-compose.yml) so we can reach proto/ and scripts/.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv

COPY device/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY device/app ./app

# Generate gRPC stubs from the shared contract at build time (never committed).
COPY proto ./proto
COPY scripts/gen_protos.sh ./scripts/gen_protos.sh
RUN sh scripts/gen_protos.sh app/generated

# One image for every device: identity comes from the DEVICE_ID env var at start.
ENV DEVICE_DB_PATH=/data/device.db \
    DEVICE_GRPC_PORT=50051
EXPOSE 50051

# Healthy only if the local gRPC server answers an Echo.
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
    CMD ["python", "-m", "app.healthcheck"]

CMD ["python", "-m", "app.main"]
