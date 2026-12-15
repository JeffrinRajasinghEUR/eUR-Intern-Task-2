"""Controller entrypoint. Routers, services and DB are wired in as we build them."""
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.core.config import get_settings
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


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Liveness probe used by Docker and the UI."""
    return {"status": "ok"}
