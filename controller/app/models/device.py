"""ORM models for the controller database.

`devices` holds identity and live state; `device_configurations` holds the
DESIRED configuration; `device_status_history` records health transitions.
The device's own SQLite database holds the APPLIED configuration.

Integrity is enforced twice: in service code (friendly errors) and in the
database itself (CHECK constraints, UNIQUE, and a trigger), so bad data cannot
get in even if a code path forgets a rule.
"""
from datetime import datetime, timezone

from sqlalchemy import (DDL, CheckConstraint, Enum, ForeignKey, Integer, String,
                        Text, event)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import HealthStatus, SyncStatus
from app.models.types import UTCDateTime


def utcnow() -> datetime:
    """Timestamps are stored in UTC."""
    return datetime.now(timezone.utc)


def _enum(enum_cls, length: int) -> Enum:
    # create_constraint=True adds a CHECK (...IN (...)) so SQLite rejects typos.
    return Enum(enum_cls, native_enum=False, length=length, create_constraint=True)


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint("consecutive_failures >= 0", name="ck_devices_failures_nonneg"),
        CheckConstraint("applied_config_version >= 0", name="ck_devices_applied_ver_nonneg"),
        CheckConstraint("grpc_port BETWEEN 1 AND 65535", name="ck_devices_port_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Identity reported by the device itself (DEVICE_ID env var, e.g. "AP-001").
    device_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    # gRPC target. Set once at onboarding; immutable (enforced by a DB trigger).
    management_ip: Mapped[str] = mapped_column(String(45), unique=True, nullable=False)
    grpc_port: Mapped[int] = mapped_column(Integer, nullable=False)

    # Reported by the device via GetDeviceInfo; never edited by the user.
    model: Mapped[str | None] = mapped_column(String(64))
    firmware_version: Mapped[str | None] = mapped_column(String(32))

    health_status: Mapped[HealthStatus] = mapped_column(
        _enum(HealthStatus, 16), default=HealthStatus.UNKNOWN, nullable=False
    )
    sync_status: Mapped[SyncStatus] = mapped_column(
        _enum(SyncStatus, 24), default=SyncStatus.SYNCED, nullable=False
    )
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Last configuration version the device acknowledged (cache of the device's copy).
    applied_config_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_seen: Mapped[datetime | None] = mapped_column(UTCDateTime)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    configuration: Mapped["DeviceConfiguration"] = relationship(
        back_populates="device", uselist=False, cascade="all, delete-orphan"
    )
    history: Mapped[list["DeviceStatusHistory"]] = relationship(
        back_populates="device",
        cascade="all, delete-orphan",
        order_by="DeviceStatusHistory.timestamp.desc()",
    )


# The management IP is the gRPC target: block any change at the database level.
event.listen(
    Device.__table__,
    "after_create",
    DDL(
        """
        CREATE TRIGGER IF NOT EXISTS trg_devices_management_ip_immutable
        BEFORE UPDATE OF management_ip ON devices
        WHEN OLD.management_ip <> NEW.management_ip
        BEGIN
            SELECT RAISE(ABORT, 'management_ip is immutable');
        END;
        """
    ),
)


class DeviceConfiguration(Base):
    """Desired configuration: one row per device."""

    __tablename__ = "device_configurations"
    __table_args__ = (
        CheckConstraint(
            "desired_vlan_id IS NULL OR desired_vlan_id BETWEEN 1 AND 4094",
            name="ck_config_vlan_range",
        ),
        CheckConstraint("config_version >= 0", name="ck_config_version_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    device_pk: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    desired_device_name: Mapped[str | None] = mapped_column(String(64))
    desired_mac_address: Mapped[str | None] = mapped_column(String(17))
    desired_ssid: Mapped[str | None] = mapped_column(String(32))
    desired_vlan_id: Mapped[int | None] = mapped_column(Integer)
    desired_location: Mapped[str | None] = mapped_column(String(128))
    desired_device_type: Mapped[str | None] = mapped_column(String(32))
    # Monotonically increasing; bumped on every accepted configuration change.
    config_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    device: Mapped[Device] = relationship(back_populates="configuration")


class DeviceStatusHistory(Base):
    """One row per health status CHANGE (never for repeated identical status)."""

    __tablename__ = "device_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_pk: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), index=True, nullable=False
    )
    previous_status: Mapped[HealthStatus | None] = mapped_column(_enum(HealthStatus, 16))
    current_status: Mapped[HealthStatus] = mapped_column(
        _enum(HealthStatus, 16), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    details: Mapped[str | None] = mapped_column(Text)

    device: Mapped[Device] = relationship(back_populates="history")
