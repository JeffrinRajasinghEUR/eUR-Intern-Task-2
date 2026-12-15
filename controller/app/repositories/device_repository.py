"""Database access for devices, configurations and history.

This is the ONLY layer that builds queries. It never commits: the service
decides where a transaction starts and ends (one commit per use case).
"""
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import (Device, DeviceConfiguration, DeviceStatusHistory,
                        HealthStatus, SyncStatus)


class DeviceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- devices -----------------------------------------------------------
    def get(self, pk: int) -> Device | None:
        return self.db.get(Device, pk)

    def get_by_device_id(self, device_id: str) -> Device | None:
        return self.db.scalar(select(Device).where(Device.device_id == device_id))

    def get_by_ip(self, ip: str) -> Device | None:
        return self.db.scalar(select(Device).where(Device.management_ip == ip))

    def find_all(
        self,
        health: HealthStatus | None = None,
        sync: SyncStatus | None = None,
        search: str | None = None,
    ) -> list[Device]:
        stmt = (
            select(Device)
            .outerjoin(DeviceConfiguration)
            .options(selectinload(Device.configuration))
            .order_by(Device.id)
        )
        if health:
            stmt = stmt.where(Device.health_status == health)
        if sync:
            stmt = stmt.where(Device.sync_status == sync)
        if search:
            term = search.strip()
            # autoescape: a literal "%" or "_" typed by the user is matched as text
            stmt = stmt.where(
                or_(
                    Device.device_id.icontains(term, autoescape=True),
                    Device.management_ip.icontains(term, autoescape=True),
                    DeviceConfiguration.desired_device_name.icontains(term, autoescape=True),
                    DeviceConfiguration.desired_location.icontains(term, autoescape=True),
                )
            )
        return list(self.db.scalars(stmt))

    def add(self, device: Device) -> None:
        self.db.add(device)
        self.db.flush()  # assigns device.id without committing

    def delete(self, device: Device) -> None:
        self.db.delete(device)

    # ---- history -----------------------------------------------------------
    def add_history(
        self,
        device_pk: int,
        previous: HealthStatus | None,
        current: HealthStatus,
        details: str | None = None,
    ) -> None:
        self.db.add(
            DeviceStatusHistory(
                device_pk=device_pk, previous_status=previous, current_status=current, details=details
            )
        )
        self.db.flush()

    def history(self, device_pk: int, limit: int, offset: int) -> list[DeviceStatusHistory]:
        stmt = (
            select(DeviceStatusHistory)
            .where(DeviceStatusHistory.device_pk == device_pk)
            .order_by(DeviceStatusHistory.timestamp.desc(), DeviceStatusHistory.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt))

    # ---- summary -----------------------------------------------------------
    def count_by_health(self) -> dict[HealthStatus, int]:
        rows = self.db.execute(
            select(Device.health_status, func.count()).group_by(Device.health_status)
        )
        return {status: n for status, n in rows}

    def count_by_sync(self) -> dict[SyncStatus, int]:
        rows = self.db.execute(
            select(Device.sync_status, func.count()).group_by(Device.sync_status)
        )
        return {status: n for status, n in rows}

    # ---- transaction control ----------------------------------------------
    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
