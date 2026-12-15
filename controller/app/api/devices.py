"""REST routes for devices. Routes only translate HTTP <-> service calls."""
from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_service
from app.models import HealthStatus, SyncStatus
from app.schemas.device import (ConfigOut, ConfigUpdate, ConfigUpdateOut,
                                ConfigValues, DeviceCreate, DeviceOut,
                                DeviceUpdate, HistoryOut, LiveConfigOut)
from app.services.device_service import ConfigUpdateResult, DeviceService

router = APIRouter(prefix="/api/devices", tags=["devices"])


def _update_out(result: ConfigUpdateResult) -> ConfigUpdateOut:
    d = result.device
    return ConfigUpdateOut(
        id=d.id,
        desired=ConfigValues.from_orm_config(d.configuration),
        desired_version=d.configuration.config_version,
        applied_version=d.applied_config_version,
        sync_status=d.sync_status,
        delivered=result.delivered,
        message=result.message,
    )


@router.get("", response_model=list[DeviceOut])
def list_devices(
    health_status: HealthStatus | None = None,
    sync_status: SyncStatus | None = None,
    search: str | None = Query(None, max_length=64, description="Matches ID, IP, name, location"),
    service: DeviceService = Depends(get_service),
) -> list[DeviceOut]:
    devices = service.list_devices(health_status, sync_status, search)
    return [DeviceOut.from_device(d) for d in devices]


@router.post("", response_model=DeviceOut, status_code=status.HTTP_201_CREATED)
async def onboard_device(body: DeviceCreate, service: DeviceService = Depends(get_service)) -> DeviceOut:
    """Onboard by IP: the controller contacts the device and reads its identity."""
    device = await service.onboard(body.management_ip, body.grpc_port)
    return DeviceOut.from_device(device)


@router.get("/{id}", response_model=DeviceOut)
def get_device(id: int, service: DeviceService = Depends(get_service)) -> DeviceOut:
    return DeviceOut.from_device(service.get_device(id))


@router.put("/{id}", response_model=DeviceOut)
async def update_device(id: int, body: DeviceUpdate, service: DeviceService = Depends(get_service)) -> DeviceOut:
    """Edit descriptive fields. management_ip can never be changed."""
    result = await service.update_config(id, body.changes())
    return DeviceOut.from_device(result.device)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(id: int, service: DeviceService = Depends(get_service)) -> Response:
    service.delete_device(id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{id}/config", response_model=ConfigOut)
async def get_config(id: int, service: DeviceService = Depends(get_service)) -> ConfigOut:
    """Desired config (controller) and, when reachable, the live copy from the device."""
    view = await service.get_config_view(id)
    d = view.device
    live = None
    if view.live is not None:
        live = LiveConfigOut(
            version=view.live.version,
            device_name=view.live.device_name,
            mac_address=view.live.mac_address,
            ssid=view.live.ssid,
            vlan_id=view.live.vlan_id,
            location=view.live.location,
            device_type=view.live.device_type,
        )
    return ConfigOut(
        id=d.id,
        desired=ConfigValues.from_orm_config(d.configuration),
        desired_version=d.configuration.config_version,
        applied_version=d.applied_config_version,
        sync_status=d.sync_status,
        device_reachable=view.live is not None,
        live=live,
    )


@router.put("/{id}/config", response_model=ConfigUpdateOut)
async def update_config(id: int, body: ConfigUpdate, service: DeviceService = Depends(get_service)) -> ConfigUpdateOut:
    """Save the desired config, bump the version, push it to the device.

    Send only the fields to change. Omitted fields stay as they are; an
    explicit null clears a field. A failed push is NOT an HTTP error: the change is saved, and the response
    says delivered=false with the resulting sync_status.
    """
    return _update_out(await service.update_config(id, body.changes()))


@router.get("/{id}/history", response_model=list[HistoryOut])
def get_history(
    id: int,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    service: DeviceService = Depends(get_service),
) -> list[HistoryOut]:
    return [HistoryOut.model_validate(h) for h in service.get_history(id, limit, offset)]
