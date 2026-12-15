"""Engine and session handling for the controller's SQLite database."""
import logging
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.base import Base

logger = logging.getLogger(__name__)


def build_engine(db_path: str) -> Engine:
    """Create an engine for a SQLite file, creating its folder if needed."""
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{db_path}",
        # FastAPI runs sync endpoints in a thread pool; allow cross-thread use.
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_conn, _record) -> None:  # noqa: ANN001
        # SQLite ignores foreign keys unless enabled on every connection.
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


engine = build_engine(get_settings().controller_db_path)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    """Create all tables that do not exist yet (models must be imported first)."""
    Base.metadata.create_all(bind=engine)
    logger.info("database initialised", extra={"status": "db_ready"})


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
