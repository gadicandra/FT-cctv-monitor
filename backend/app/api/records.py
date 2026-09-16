"""Speed-records data endpoint. In-memory for M1 -- Section 12 persistence
is M1.2, not built yet.

Thin router only: reads through WorkerManager, nothing else. Must never
import from vision/ -- that boundary is FR-23, enforced by
tests/test_boundaries.py.
"""
from fastapi import APIRouter, Depends

from backend.app.api.dependencies import get_worker_manager
from backend.app.services.worker_manager import WorkerManager

router = APIRouter(prefix="/api", tags=["records"])

from sqlalchemy.orm import Session
from backend.app.db.database import get_db

@router.get("/speed-records")
def list_speed_records(
    db: Session = Depends(get_db),
    manager: WorkerManager = Depends(get_worker_manager)
) -> dict:
    from backend.app.db.models import SpeedRecord, Camera
    
    query = db.query(SpeedRecord, Camera.name.label("camera_name")).join(Camera, SpeedRecord.camera_id == Camera.id)
    total = query.count()
    records = query.order_by(SpeedRecord.id.desc()).limit(50).all()
    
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
        "page": 1,
        "page_size": 50,
        "excluded_implausible": 0,
        "camera_status": manager.get_status()["status"],
    }
