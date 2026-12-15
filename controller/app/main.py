"""Controller entrypoint. Routers, services and DB are wired in as we build them."""
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.api import devices, health, summary
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import setup_logging
from app.database.session import init_db
import app.models  # noqa: F401  (registers tables with Base.metadata)

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger("controller")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Code before `yield` runs at startup, code after it at shutdown.

    On Day 8 the background echo monitor is started and cancelled here.
    """
    logger.info("controller starting", extra={"status": "startup"})
    init_db()
    yield
    logger.info("controller stopping", extra={"status": "shutdown"})


app = FastAPI(title="Network Controller", lifespan=lifespan)
register_exception_handlers(app)
app.include_router(health.router)
app.include_router(devices.router)
app.include_router(summary.router)
