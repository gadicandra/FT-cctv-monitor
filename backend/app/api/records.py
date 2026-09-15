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


@router.get("/speed-records")
def list_speed_records(manager: WorkerManager = Depends(get_worker_manager)) -> dict:
    items = manager.get_speed_records()
    return {
        "items": items,
        "total": len(items),
        "camera_status": manager.get_status()["status"],
    }
