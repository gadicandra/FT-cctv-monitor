"""Camera control endpoints (FR-22).

Thin routers only: this module talks to WorkerManager and nothing else.
It must never import from vision/ -- that boundary is FR-23, enforced by
tests/test_boundaries.py.
"""
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.app.api.dependencies import get_worker_manager
from backend.app.services.worker_manager import CameraAlreadyRunningError, WorkerManager

REPO_ROOT = Path(__file__).resolve().parents[3]

router = APIRouter(prefix="/api/cameras", tags=["cameras"])


class StartCameraRequest(BaseModel):
    # M1: a path to a camera config JSON (e.g. configs/cameras/dtntf.json).
    # M2 replaces this with a camera ID once cameras live in the database.
    config_path: str


from sqlalchemy.orm import Session
from backend.app.db.database import get_db

@router.post("/start")
def start_camera(
    body: StartCameraRequest, 
    manager: WorkerManager = Depends(get_worker_manager),
    db: Session = Depends(get_db)
) -> dict:
    config_path = REPO_ROOT / body.config_path
    if not config_path.is_file():
        raise HTTPException(status_code=404, detail=f"Config file not found: {body.config_path}")

    camera_config = json.loads(config_path.read_text())

    try:
        from backend.app.services.worker import CalibrationError
        manager.start_camera(camera_config, db)
    except CameraAlreadyRunningError:
        raise HTTPException(status_code=409, detail="Camera already running")
    except CalibrationError as e:
        raise HTTPException(status_code=409, detail={"reason": "calibration_required", "message": str(e)})

    return {"status": "started", "camera_name": camera_config.get("camera_name")}


@router.post("/stop")
def stop_camera(manager: WorkerManager = Depends(get_worker_manager)) -> dict:
    manager.stop_camera()
    return {"status": "stopped"}


@router.get("/status")
def get_status(manager: WorkerManager = Depends(get_worker_manager)) -> dict:
    return manager.get_status()
