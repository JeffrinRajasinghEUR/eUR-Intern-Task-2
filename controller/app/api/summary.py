from fastapi import APIRouter, Depends

from app.api.deps import get_service
from app.schemas.device import SummaryOut
from app.services.device_service import DeviceService

router = APIRouter(prefix="/api", tags=["monitoring"])


@router.get("/summary", response_model=SummaryOut)
def summary(service: DeviceService = Depends(get_service)) -> SummaryOut:
    return SummaryOut(**service.get_summary())
