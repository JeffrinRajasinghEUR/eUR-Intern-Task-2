"""Controller entrypoint. Routers, services and DB are wired in as we build them."""
import logging

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.logging import setup_logging

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger("controller")

app = FastAPI(title="Network Controller")


@app.on_event("startup")
def on_startup() -> None:
    logger.info("controller starting", extra={"status": "startup"})


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Liveness probe used by Docker and the UI."""
    return {"status": "ok"}
