"""Speed-records data endpoint (FR-20: table and filtering).

Thin router only: reads through WorkerManager, nothing else. Must never
import from vision/ -- that boundary is FR-23, enforced by
tests/test_boundaries.py.
"""
import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from backend.app.api.dependencies import get_current_user, get_worker_manager
from backend.app.db.models import User
from backend.app.services.worker_manager import WorkerManager

# Pilot-scope auth (M1.6 addendum): see cameras.py's router for the
# reasoning -- speed records are not public.
router = APIRouter(prefix="/api", tags=["records"], dependencies=[Depends(get_current_user)])

from sqlalchemy.orm import Session
from backend.app.db.database import get_db

MAX_PAGE_SIZE = 200


@router.get("/speed-records")
def list_speed_records(
    camera_id: int | None = None,
    vehicle_class: str | None = None,
    overspeed_only: bool = False,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
    manager: WorkerManager = Depends(get_worker_manager)
) -> dict:
    from backend.app.db.models import SpeedRecord, Camera

    if page < 1:
        raise HTTPException(status_code=422, detail="page must be >= 1")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise HTTPException(status_code=422, detail=f"page_size must be between 1 and {MAX_PAGE_SIZE}")

    query = db.query(SpeedRecord, Camera.name.label("camera_name")).join(Camera, SpeedRecord.camera_id == Camera.id)

    if camera_id is not None:
        query = query.filter(SpeedRecord.camera_id == camera_id)
    if vehicle_class is not None:
        query = query.filter(SpeedRecord.vehicle_class == vehicle_class)
    if overspeed_only:
        query = query.filter(SpeedRecord.is_overspeed == True)
    if start_time is not None:
        query = query.filter(SpeedRecord.exit_timestamp >= _parse_time_param("start_time", start_time))
    if end_time is not None:
        query = query.filter(SpeedRecord.exit_timestamp <= _parse_time_param("end_time", end_time))

    total = query.count()
    records = (
        query.order_by(SpeedRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for rec, cam_name in records:
        items.append({
            "id": rec.id,
            "camera_id": rec.camera_id,
            "camera_name": cam_name,
            "track_id": rec.track_id,
            "vehicle_class": rec.vehicle_class,
            "speed_kmh": round(rec.speed_kmh, 2),
            "direction": rec.direction,
            "entry_timestamp": rec.entry_timestamp.isoformat() if rec.entry_timestamp else None,
            "exit_timestamp": rec.exit_timestamp.isoformat() if rec.exit_timestamp else None,
            "elapsed_seconds": round(rec.elapsed_seconds, 2) if rec.elapsed_seconds else None,
            "zone_distance_m": round(rec.zone_distance_m, 2) if rec.zone_distance_m else None,
            "is_overspeed": rec.is_overspeed,
            "applied_speed_limit_kmh": rec.applied_speed_limit_kmh,
            "quality_flag": rec.quality_flag,
            "has_snapshot": bool(rec.snapshot_path),
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "excluded_implausible": 0,
        "camera_status": manager.get_status()["status"],
    }


@router.get("/speed-records/{record_id}/snapshot")
def get_speed_record_snapshot(
    record_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    """FR-16: snapshots are served only through an authenticated endpoint."""
    from backend.app.db.models import SpeedRecord

    rec = db.query(SpeedRecord).filter(SpeedRecord.id == record_id).first()
    if rec is None:
        raise HTTPException(status_code=404, detail="Speed record not found")
    if not rec.snapshot_path or not Path(rec.snapshot_path).exists():
        raise HTTPException(status_code=404, detail="No snapshot stored for this record")
    return FileResponse(rec.snapshot_path, media_type="image/jpeg")


def _parse_time_param(name: str, value: str) -> datetime.datetime:
    try:
        return datetime.datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"{name} must be an ISO 8601 datetime, got {value!r}")
