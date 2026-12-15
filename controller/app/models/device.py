"""ORM models for the controller database.

`devices` holds identity and live state; `device_configurations` holds the
DESIRED configuration; `device_status_history` records health transitions.
The device's own SQLite database holds the APPLIED configuration.
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import HealthStatus, SyncStatus


def utcnow() -> datetime:
    """Timestamps are stored in UTC."""
    return datetime.now(timezone.utc)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Identity reported by the device itself (DEVICE_ID env var, e.g. "AP-001").
    device_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    # gRPC target. Set once at onboarding; immutable afterwards.
    management_ip: Mapped[str] = mapped_column(String(45), unique=True, nullable=False)
    grpc_port: Mapped[int] = mapped_column(Integer, nullable=False)

    health_status: Mapped[HealthStatus] = mapped_column(
        Enum(HealthStatus, native_enum=False, length=16), default=HealthStatus.UNKNOWN
    )
    sync_status: Mapped[SyncStatus] = mapped_column(
        Enum(SyncStatus, native_enum=False, length=24), default=SyncStatus.SYNCED
    )
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    # Last configuration version the device acknowledged.
    applied_config_version: Mapped[int] = mapped_column(Integer, default=0)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    configuration: Mapped["DeviceConfiguration"] = relationship(
        back_populates="device", uselist=False, cascade="all, delete-orphan"
    )
    history: Mapped[list["DeviceStatusHistory"]] = relationship(
        back_populates="device",
        cascade="all, delete-orphan",
        order_by="DeviceStatusHistory.timestamp.desc()",
    )


class DeviceConfiguration(Base):
    """Desired configuration: one row per device."""

    __tablename__ = "device_configurations"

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
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    device: Mapped[Device] = relationship(back_populates="configuration")


class DeviceStatusHistory(Base):
    """One row per health status CHANGE (never for repeated identical status)."""

    __tablename__ = "device_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_pk: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), index=True, nullable=False
    )
    previous_status: Mapped[HealthStatus | None] = mapped_column(
        Enum(HealthStatus, native_enum=False, length=16)
    )
    current_status: Mapped[HealthStatus] = mapped_column(
        Enum(HealthStatus, native_enum=False, length=16), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    details: Mapped[str | None] = mapped_column(Text)

    device: Mapped[Device] = relationship(back_populates="history")
