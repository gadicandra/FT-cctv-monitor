# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""DISKA batch processing endpoints (PRD §6.10, FR-34). Logged-in only."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_current_user, require_developer
from backend.app.db.database import get_db
from backend.app.db.models import Camera, DiskaFile
from backend.app.services.diska_batch import BatchAlreadyRunningError, DiskaBatchRunner
from backend.app.services.diska_client import DiskaConfig, DiskaError

router = APIRouter(prefix="/api/diska", tags=["diska"], dependencies=[Depends(require_developer)])

def get_runner(request: Request) -> DiskaBatchRunner:
    return request.app.state.diska_runner

class StartBatchRequest(BaseModel):
    camera_id: int

@router.get("/config")
def get_config() -> dict:
    """Which folders a run would use -- never the user or password."""
    try:
        config = DiskaConfig.from_env()
    except DiskaError as e:
        return {"configured": False, "detail": str(e)}
    return {"configured": True, "input_dir": config.input_dir, "output_dir": config.output_dir}

@router.post("/start")
def start_batch(body: StartBatchRequest, runner: DiskaBatchRunner = Depends(get_runner),
                db: Session = Depends(get_db)) -> dict:
    camera = db.query(Camera).filter(Camera.id == body.camera_id, Camera.is_deleted == False).first()  # noqa: E712
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    if camera.helmet_portal:
        raise HTTPException(status_code=409, detail="DISKA batch runs are for speed cameras only")
    try:
        runner.start(body.camera_id)
    except BatchAlreadyRunningError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except DiskaError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"status": "started"}

@router.post("/stop")
def stop_batch(runner: DiskaBatchRunner = Depends(get_runner)) -> dict:
    runner.stop()
    return {"status": "stopped"}

@router.get("/status")
def batch_status(runner: DiskaBatchRunner = Depends(get_runner)) -> dict:
    return runner.status()

@router.get("/files")
def list_files(limit: int = 100, db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(DiskaFile).order_by(DiskaFile.id.desc()).limit(min(max(limit, 1), 500)).all()
    return [
        {
            "id": r.id, "name": r.path.rsplit("/", 1)[-1], "status": r.status, "error_message": r.error_message,
            "overspeed_count": r.overspeed_count, "result_dir": r.result_dir,
            "recording_start": r.recording_start.isoformat() + "Z" if r.recording_start else None,
            "processed_at": r.processed_at.isoformat() + "Z" if r.processed_at else None,
        }
        for r in rows
    ]
