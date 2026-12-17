"""Background health monitor: periodic gRPC Echo checks and automatic reconciliation."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.grpc_client.base import DeviceClient, EchoResult
from app.grpc_client.errors import DeviceProtocolError, DeviceUnreachableError
from app.models import HealthStatus
from app.models.device import utcnow
from app.repositories.device_repository import DeviceRepository
from app.services.device_service import DeviceService
from app.services.status import apply_health_status, evaluate_echo_outcome

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _DeviceTarget:
    id: int
    device_id: str
    management_ip: str
    grpc_port: int


class HealthMonitor:
    """Periodically echoes every registered device and triggers config reconciliation."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
        client: DeviceClient,
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._client = client
        self._settings = settings

    def _load_targets(self) -> list[_DeviceTarget]:
        db = self._session_factory()
        try:
            devices = DeviceRepository(db).find_all()
            return [
                _DeviceTarget(d.id, d.device_id, d.management_ip, d.grpc_port)
                for d in devices
            ]
        finally:
            db.close()

    def _record_echo_success(self, pk: int, _echo: EchoResult) -> bool:
        db = self._session_factory()
        try:
            repo = DeviceRepository(db)
            device = repo.get(pk)
            if device is None:
                return False
            transition = evaluate_echo_outcome(
                device.health_status,
                device.consecutive_failures,
                succeeded=True,
                offline_after=self._settings.offline_after_failures,
            )
            device.consecutive_failures = transition.consecutive_failures
            device.last_seen = utcnow()
            changed = apply_health_status(repo, device, transition.health_status, transition.details)
            repo.commit()
            return changed
        finally:
            db.close()

    def _record_echo_failure(self, pk: int, reason: str) -> tuple[bool, int, HealthStatus] | None:
        db = self._session_factory()
        try:
            repo = DeviceRepository(db)
            device = repo.get(pk)
            if device is None:
                return None
            transition = evaluate_echo_outcome(
                device.health_status,
                device.consecutive_failures,
                succeeded=False,
                offline_after=self._settings.offline_after_failures,
                failure_reason=reason,
            )
            device.consecutive_failures = transition.consecutive_failures
            changed = apply_health_status(repo, device, transition.health_status, transition.details)
            repo.commit()
            return changed, transition.consecutive_failures, transition.health_status
        finally:
            db.close()

    async def _echo_one(self, target: _DeviceTarget) -> EchoResult | Exception:
        timeout = self._settings.echo_timeout_seconds
        try:
            # Give the gRPC client's own deadline a small margin so its richer
            # DeviceUnreachableError fires first; still caps clients that ignore timeouts.
            return await asyncio.wait_for(
                self._client.echo(target.management_ip, target.grpc_port),
                timeout=timeout * 1.25 if timeout > 0 else timeout,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - isolate per-device echo failure
            return exc

    async def _handle_result(self, target: _DeviceTarget, result: EchoResult | BaseException) -> None:
        if isinstance(result, asyncio.CancelledError):
            raise result
        try:
            if isinstance(result, BaseException):
                reason = (
                    result.reason
                    if isinstance(result, (DeviceUnreachableError, DeviceProtocolError))
                    else (str(result) or type(result).__name__)
                )
                logger.info(
                    "echo failed: %s",
                    reason,
                    extra={"device_id": target.device_id, "status": "ECHO_FAILED"},
                )
                recorded = await run_in_threadpool(self._record_echo_failure, target.id, reason)
                if recorded and recorded[0]:
                    _, failures, status = recorded
                    logger.warning(
                        "device marked %s after %d consecutive failures",
                        status.value,
                        failures,
                        extra={"device_id": target.device_id, "status": status.value},
                    )
                return

            logger.info(
                "echo succeeded",
                extra={
                    "device_id": target.device_id,
                    "status": HealthStatus.ONLINE.value,
                    "config_version": result.config_version,
                },
            )
            changed = await run_in_threadpool(self._record_echo_success, target.id, result)
            if changed:
                logger.info(
                    "device transitioned to ONLINE",
                    extra={
                        "device_id": target.device_id,
                        "status": HealthStatus.ONLINE.value,
                        "config_version": result.config_version,
                    },
                )

            db = self._session_factory()
            try:
                service = DeviceService(DeviceRepository(db), self._client, self._settings)
                await service.reconcile(target.id, reported_version=result.config_version)
            finally:
                db.close()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - never let one device break the monitor cycle
            logger.exception("error handling echo result", extra={"device_id": target.device_id})

    async def run_cycle(self) -> None:
        """Run one echo + health/reconciliation pass across all registered devices."""
        targets = await run_in_threadpool(self._load_targets)
        if not targets:
            return
        results = await asyncio.gather(
            *[self._echo_one(t) for t in targets],
            return_exceptions=True,
        )
        await asyncio.gather(
            *[self._handle_result(target, res) for target, res in zip(targets, results)],
            return_exceptions=True,
        )

    async def run_forever(self) -> None:
        """Run one cycle immediately, then repeat on a monotonic deadline."""
        loop = asyncio.get_running_loop()
        next_run = loop.time()
        while True:
            try:
                await self.run_cycle()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - keep monitor alive across transient DB errors
                logger.exception("health monitor cycle failed")
            next_run += self._settings.echo_interval_seconds
            now = loop.time()
            if next_run < now:
                next_run = now
            await asyncio.sleep(next_run - now)
