"""Controller entrypoint. Routers, services and DB are wired in as we build them."""
import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from typing import AsyncIterator

from fastapi import FastAPI

from app.api import devices, health, summary
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import setup_logging
from app.database.session import SessionLocal, init_db
from app.grpc_client import get_device_client
import app.models  # noqa: F401  (registers tables with Base.metadata)
from app.services.health_monitor import HealthMonitor

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger("controller")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start the background echo monitor on startup and cancel it cleanly on shutdown."""
    logger.info("controller starting", extra={"status": "startup"})
    init_db()
    client_factory = app.dependency_overrides.get(get_device_client, get_device_client)
    monitor = HealthMonitor(
        session_factory=SessionLocal,
        client=client_factory(),
        settings=get_settings(),
    )
    monitor_task = asyncio.create_task(monitor.run_forever(), name="health-monitor")
    app.state.monitor_task = monitor_task
    try:
        yield
    finally:
        logger.info("controller stopping", extra={"status": "shutdown"})
        monitor_task.cancel()
        with suppress(asyncio.CancelledError):
            await monitor_task


app = FastAPI(title="Network Controller", lifespan=lifespan)
register_exception_handlers(app)
app.include_router(health.router)
app.include_router(devices.router)
app.include_router(summary.router)
