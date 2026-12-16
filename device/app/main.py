"""Device entrypoint: open the database, start the gRPC server, stop cleanly on SIGTERM."""
import logging
import signal
import sys
import threading

from app.config import ConfigError, Settings
from app.database import DeviceDatabase, IdentityMismatchError, Identity
from app.device_service import DeviceService, default_config
from app.grpc_server import build_server
from app.logging_setup import setup_logging

logger = logging.getLogger("device")


def main() -> int:
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    setup_logging(settings.log_level)

    db = DeviceDatabase(settings.db_path)
    try:
        identity = db.initialise(
            Identity(settings.device_id, settings.model, settings.firmware_version),
            default_config(settings),
        )
    except IdentityMismatchError as exc:
        logger.error("refusing to start: %s", exc)
        return 3

    service = DeviceService(db)
    server, port = build_server(service, "0.0.0.0", settings.grpc_port, settings.max_workers)
    server.start()
    logger.info(
        "device started: gRPC listening on port %d (config version %d)",
        port, db.get_config().version,
        extra={"device_id": identity.device_id, "status": "started"},
    )

    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    stop.wait()

    logger.info("shutting down", extra={"device_id": identity.device_id, "status": "stopping"})
    server.stop(grace=5).wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
