"""The device's own SQLite database: identity + applied configuration + version.

Two single-row tables (CHECK id = 1). Every write is one atomic transaction, so
a crash in the middle of applying a configuration can never leave a half-written
state: after a restart the device holds either the old version or the new one.
Each call opens a short-lived connection, which is safe with a gRPC thread pool.
"""
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS device_identity (
    id               INTEGER PRIMARY KEY CHECK (id = 1),
    device_id        TEXT NOT NULL,
    model            TEXT NOT NULL,
    firmware_version TEXT NOT NULL,
    created_at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS applied_config (
    id             INTEGER PRIMARY KEY CHECK (id = 1),
    config_version INTEGER NOT NULL CHECK (config_version >= 0),
    device_name    TEXT,
    mac_address    TEXT,
    ssid           TEXT,
    vlan_id        INTEGER CHECK (vlan_id IS NULL OR vlan_id BETWEEN 1 AND 4094),
    location       TEXT,
    device_type    TEXT,
    updated_at     TEXT NOT NULL
);
"""


class IdentityMismatchError(Exception):
    """The database belongs to a different DEVICE_ID than this container was given."""


@dataclass(frozen=True)
class Identity:
    device_id: str
    model: str
    firmware_version: str


@dataclass(frozen=True)
class ConfigFields:
    device_name: str | None = None
    mac_address: str | None = None
    ssid: str | None = None
    vlan_id: int | None = None
    location: str | None = None
    device_type: str | None = None


_FIELD_NAMES = [f.name for f in fields(ConfigFields)]


@dataclass(frozen=True)
class StoredConfig:
    version: int
    fields: ConfigFields
    updated_at: datetime


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DeviceDatabase:
    def __init__(self, path: str) -> None:
        self.path = path

    # ---- connection helpers -------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")  # take the write lock up front
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    # ---- lifecycle ----------------------------------------------------------
    def initialise(self, identity: Identity, default_config: ConfigFields) -> Identity:
        """Create tables; on first boot seed identity and version-0 defaults.

        On later boots the stored identity wins, and must match DEVICE_ID.
        """
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(SCHEMA)
        finally:
            conn.close()
        with self._transaction() as conn:
            row = conn.execute("SELECT * FROM device_identity WHERE id = 1").fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO device_identity VALUES (1, ?, ?, ?, ?)",
                    (identity.device_id, identity.model, identity.firmware_version, _now()),
                )
                conn.execute(
                    "INSERT INTO applied_config VALUES (1, 0, ?, ?, ?, ?, ?, ?, ?)",
                    (*(getattr(default_config, n) for n in _FIELD_NAMES), _now()),
                )
                return identity
            if row["device_id"] != identity.device_id:
                raise IdentityMismatchError(
                    f"database belongs to {row['device_id']!r} but DEVICE_ID is {identity.device_id!r}"
                )
            return Identity(row["device_id"], row["model"], row["firmware_version"])

    # ---- reads --------------------------------------------------------------
    def get_identity(self) -> Identity:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM device_identity WHERE id = 1").fetchone()
        finally:
            conn.close()
        return Identity(row["device_id"], row["model"], row["firmware_version"])

    def get_config(self) -> StoredConfig:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM applied_config WHERE id = 1").fetchone()
        finally:
            conn.close()
        return StoredConfig(
            version=row["config_version"],
            fields=ConfigFields(**{n: row[n] for n in _FIELD_NAMES}),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    # ---- write --------------------------------------------------------------
    def apply_if_newer(self, version: int, config: ConfigFields) -> tuple[str, int]:
        """Atomic compare-and-set on the version.

        Returns (outcome, version_held_afterwards), outcome one of
        "APPLIED", "ALREADY_APPLIED", "STALE_VERSION".
        """
        with self._transaction() as conn:
            current = conn.execute("SELECT config_version FROM applied_config WHERE id = 1").fetchone()[0]
            if version == current:
                return "ALREADY_APPLIED", current
            if version < current:
                return "STALE_VERSION", current
            assignments = ", ".join(f"{n} = ?" for n in _FIELD_NAMES)
            conn.execute(
                f"UPDATE applied_config SET config_version = ?, {assignments}, updated_at = ? WHERE id = 1",
                (version, *(getattr(config, n) for n in _FIELD_NAMES), _now()),
            )
            return "APPLIED", version
