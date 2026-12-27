"""Push device registration and notification settings (job seekers only). A device row belongs to one user: another
user's id is a 404. The full push token is accepted on registration and never returned or logged.
"""
from __future__ import annotations
import logging
from datetime import UTC, datetime
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.db.session import get_db
from app.models import NotificationSettings, PushDevice, PushOutbox, User
from app.schemas import NotificationSettingsRead, NotificationSettingsWrite, PushDeviceCreate, PushDeviceRead
from app.services.apm_observability import stable_hash
from app.services.notify import get_settings
from app.services.push import MAX_ACTIVE_DEVICES, mask_token
logger = logging.getLogger("skillradar.push")
router = APIRouter(tags=["push"], dependencies=[Depends(require_role("job_seeker"))])
_seeker = Depends(require_role("job_seeker"))
def _log(action: str, user: User, **fields: Any) -> None:
    logger.info(action.replace(".", " ").replace("_", " "), extra={"ecs": {"event.action": action, "skillradar.user_hash": stable_hash(user.id), **fields}})
def _read(device: PushDevice) -> PushDeviceRead:
    return PushDeviceRead(id=device.id, platform=device.platform, token_suffix=mask_token(device.expo_token), created_at=device.created_at, last_seen_at=device.last_seen_at)
def _active_count(db: Session, user_id: str) -> int:
    return db.query(PushDevice).filter(PushDevice.user_id == user_id, PushDevice.disabled_at.is_(None)).count()
@router.post("/push/devices", response_model=PushDeviceRead, status_code=status.HTTP_201_CREATED)
def register_device(payload: PushDeviceCreate, response: Response, db: Session = Depends(get_db), user: User = _seeker) -> PushDeviceRead:
    set_transaction_name("skillradar.push.devices.register")
    now = datetime.now(UTC)
    device = db.query(PushDevice).filter(PushDevice.expo_token == payload.expo_token).first()
    reassigned = False
    if device is None:
        if _active_count(db, user.id) >= MAX_ACTIVE_DEVICES:
            raise HTTPException(status.HTTP_409_CONFLICT, "device_limit_reached")
        device = PushDevice(user_id=user.id, expo_token=payload.expo_token, platform=payload.platform, last_seen_at=now)
        db.add(device)
    else:
        response.status_code = status.HTTP_200_OK
        if (device.user_id != user.id or device.disabled_at is not None) and _active_count(db, user.id) >= MAX_ACTIVE_DEVICES:
            raise HTTPException(status.HTTP_409_CONFLICT, "device_limit_reached")
        if device.user_id != user.id:
            # Messages queued for the previous owner must never reach the new owner of this device.
            db.query(PushOutbox).filter(PushOutbox.device_id == device.id, PushOutbox.status.in_(("pending", "sent"))).update(
                {"status": "dead", "last_error_class": "DeviceReassigned"}, synchronize_session=False
            )
            device.user_id = user.id
            reassigned = True
        device.platform, device.disabled_at, device.failure_count, device.last_seen_at = payload.platform, None, 0, now
    db.commit()
    db.refresh(device)
    _log("push.device_registered", user, **{"skillradar.platform": device.platform, "skillradar.reassigned": reassigned, "skillradar.device_hash": stable_hash(device.id)})
    return _read(device)
@router.get("/push/devices", response_model=list[PushDeviceRead])
def list_devices(db: Session = Depends(get_db), user: User = _seeker) -> list[PushDeviceRead]:
    devices = db.query(PushDevice).filter(PushDevice.user_id == user.id, PushDevice.disabled_at.is_(None)).order_by(PushDevice.id).all()
    return [_read(d) for d in devices]
@router.delete("/push/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(device_id: int, db: Session = Depends(get_db), user: User = _seeker) -> Response:
    device = db.query(PushDevice).filter(PushDevice.id == device_id, PushDevice.user_id == user.id).first()
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found")
    db.delete(device)
    db.commit()
    _log("push.device_removed", user, **{"skillradar.device_hash": stable_hash(device_id)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
@router.get("/notification-settings", response_model=NotificationSettingsRead)
def get_notification_settings(db: Session = Depends(get_db), user: User = _seeker) -> NotificationSettings:
    row = get_settings(db, user.id)
    if row is None:
        row = NotificationSettings(user_id=user.id, push_enabled=True, in_app_enabled=True, timezone="Europe/London", kinds={})
        db.add(row)
        db.commit()
        db.refresh(row)
    return row
@router.put("/notification-settings", response_model=NotificationSettingsRead)
def put_notification_settings(payload: NotificationSettingsWrite, db: Session = Depends(get_db), user: User = _seeker) -> NotificationSettings:
    set_transaction_name("skillradar.push.settings.put")
    row = get_settings(db, user.id)
    if row is None:
        row = NotificationSettings(user_id=user.id)
        db.add(row)
    for name, value in payload.model_dump().items():
        setattr(row, name, value)
    db.commit()
    db.refresh(row)
    return row
