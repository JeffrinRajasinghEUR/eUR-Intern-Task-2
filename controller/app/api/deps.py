"""FastAPI dependencies: build a service with its repository and device client."""
from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.grpc_client import get_device_client
from app.grpc_client.base import DeviceClient
from app.repositories.device_repository import DeviceRepository
from app.services.device_service import DeviceService


def get_service(
    db: Session = Depends(get_db),
    client: DeviceClient = Depends(get_device_client),
) -> DeviceService:
    return DeviceService(DeviceRepository(db), client, get_settings())
