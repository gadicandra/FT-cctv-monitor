# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Helmet violation endpoints.

Mirrors the speed side: camera control (cameras.py), MJPEG (streams.py),
records + export + filtered delete (records.py). Thin router only -- talks
to the DB and HelmetWorkerManager, never to vision/ (FR-23,
tests/test_boundaries.py).
"""
import asyncio
import datetime
import logging
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.orm.query import Query

from backend.app.api.dependencies import get_current_user, require_developer
from backend.app.db.database import get_db
from backend.app.db.models import Camera, HelmetViolation, User
from backend.app.services.helmet_worker import HelmetZoneError
from backend.app.services.helmet_worker_manager import (
    HelmetCameraAlreadyRunningError,
    HelmetWorkerManager,
    NotAHelmetCameraError,
)
from backend.app.services.xlsx_export import build_xlsx

logger = logging.getLogger(__name__)

# Same auth as every other router: every endpoint needs a logged-in session.
router = APIRouter(prefix="/api/helmet", tags=["helmet"], dependencies=[Depends(require_developer)])

MAX_PAGE_SIZE = 200
MAX_EXPORT_ROWS = 100_000
DELETE_CHUNK_SIZE = 500
MJPEG_BOUNDARY = "frame"
FRAME_POLL_INTERVAL_SECONDS = 0.04
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EVIDENCE_KINDS = ("head", "subject", "context")

def get_helmet_worker_manager(request: Request) -> HelmetWorkerManager:
    return request.app.state.helmet_worker_manager

# --- control (FR-27) ----------------------------------------------------------

class StartHelmetRequest(BaseModel):
    camera_id: int

@router.post("/start")
def start_helmet(body: StartHelmetRequest, manager: HelmetWorkerManager = Depends(get_helmet_worker_manager),
                 db: Session = Depends(get_db)) -> dict:
    try:
        manager.start_camera(body.camera_id, db)
    except HelmetCameraAlreadyRunningError:
        raise HTTPException(status_code=409, detail="A helmet camera is already running")
    except NotAHelmetCameraError as e:
        raise HTTPException(status_code=409, detail={"reason": "not_a_helmet_camera", "message": str(e)})
    except HelmetZoneError as e:
        raise HTTPException(status_code=409, detail={"reason": "zone_frame_size_mismatch", "message": str(e)})
    return {"status": "started", "camera_id": body.camera_id}

@router.post("/stop")
def stop_helmet(manager: HelmetWorkerManager = Depends(get_helmet_worker_manager)) -> dict:
    manager.stop_camera()
    return {"status": "stopped"}

@router.get("/status")
def helmet_status(manager: HelmetWorkerManager = Depends(get_helmet_worker_manager)) -> dict:
    return manager.get_status()

async def _mjpeg(manager: HelmetWorkerManager, request: Request):
    try:
        while True:
            if await request.is_disconnected() or manager.get_status()["status"] != "running":
                return
            frame = manager.get_frame()
            if frame is not None:
                yield b"--" + MJPEG_BOUNDARY.encode() + b"\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            await asyncio.sleep(FRAME_POLL_INTERVAL_SECONDS)
    finally:
        logger.info("Helmet MJPEG stream closed")

@router.get("/stream")
async def helmet_stream(request: Request, manager: HelmetWorkerManager = Depends(get_helmet_worker_manager)):
    if manager.get_status()["status"] != "running":
        raise HTTPException(status_code=404, detail="No helmet camera running")
    return StreamingResponse(_mjpeg(manager, request), media_type=f"multipart/x-mixed-replace; boundary={MJPEG_BOUNDARY}")

# --- records (FR-30) ----------------------------------------------------------

def _filtered(db: Session, camera_id, lane, review_status, start_time, end_time) -> Query:
    """Shared by list, export and delete so they can never disagree about
    what a set of filters matches -- same rule as records.py."""
    query = db.query(HelmetViolation, Camera.name.label("camera_name")).join(Camera, HelmetViolation.camera_id == Camera.id)
    if camera_id is not None:
        query = query.filter(HelmetViolation.camera_id == camera_id)
    if lane is not None:
        query = query.filter(HelmetViolation.lane == lane)
    if review_status is not None:
        query = query.filter(HelmetViolation.review_status == review_status)
    if start_time is not None:
        query = query.filter(HelmetViolation.captured_at >= _parse_time("start_time", start_time))
    if end_time is not None:
        query = query.filter(HelmetViolation.captured_at <= _parse_time("end_time", end_time))
    return query

ReviewFilter = Literal["pending", "confirmed", "rejected"]

@router.get("/violations")
def list_violations(camera_id: int | None = None, lane: str | None = None, review_status: ReviewFilter | None = None,
                    start_time: str | None = None, end_time: str | None = None, page: int = 1, page_size: int = 50,
                    db: Session = Depends(get_db), manager: HelmetWorkerManager = Depends(get_helmet_worker_manager)) -> dict:
    if page < 1:
        raise HTTPException(status_code=422, detail="page must be >= 1")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise HTTPException(status_code=422, detail=f"page_size must be between 1 and {MAX_PAGE_SIZE}")
    query = _filtered(db, camera_id, lane, review_status, start_time, end_time)
    total = query.count()
    rows = query.order_by(HelmetViolation.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [_to_item(v, name) for v, name in rows],
        "total": total, "page": page, "page_size": page_size,
        "camera_status": manager.get_status()["status"],
    }

# Literal paths before /violations/{violation_id}/... -- same registration-
# order rule as cameras.py's /start, /stop, /status.
@router.get("/violations/export.xlsx")
def export_violations(camera_id: int | None = None, lane: str | None = None, review_status: ReviewFilter | None = None,
                      start_time: str | None = None, end_time: str | None = None, tz_offset_minutes: int = 0,
                      db: Session = Depends(get_db)) -> Response:
    if not -14 * 60 <= tz_offset_minutes <= 14 * 60:
        raise HTTPException(status_code=422, detail="tz_offset_minutes must be within +-840")
    query = _filtered(db, camera_id, lane, review_status, start_time, end_time)
    total = query.count()
    if total == 0:
        raise HTTPException(status_code=404, detail="No helmet violations match these filters")
    if total > MAX_EXPORT_ROWS:
        raise HTTPException(status_code=422, detail=f"{total} violations match, more than {MAX_EXPORT_ROWS} -- narrow the filters first")
    offset = datetime.timedelta(minutes=tz_offset_minutes)
    rows = []
    for v, name in query.order_by(HelmetViolation.id.desc()).all():
        local = v.captured_at - offset if v.captured_at else None
        rows.append([v.id, name, local.strftime("%Y-%m-%d") if local else "", local.strftime("%H:%M:%S") if local else "",
                     v.lane, (v.role or "").capitalize(), round(v.detection_confidence or 0, 2), v.model_version,
                     v.review_status.capitalize()])
    content = build_xlsx("Helmet Violations",
                         ["ID", "CAMERA", "DATE", "TIME", "LANE", "ROLE", "CONF", "MODEL", "REVIEW"],
                         rows, [8, 24, 12, 10, 10, 12, 8, 12, 12])
    filename = f"helmet-violations-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.xlsx"
    return Response(content=content, media_type=XLSX_MEDIA_TYPE,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})

class ReviewRequest(BaseModel):
    review_status: Literal["confirmed", "rejected", "pending"]

@router.put("/violations/{violation_id}/review")
def review_violation(violation_id: int, body: ReviewRequest, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)) -> dict:
    """FR-30: only the review fields change -- the detection itself (class,
    confidence, vote, model version, evidence) is never edited."""
    v = db.query(HelmetViolation).filter(HelmetViolation.id == violation_id).first()
    if v is None:
        raise HTTPException(status_code=404, detail="Violation not found")
    v.review_status = body.review_status
    v.reviewed_by = user.id if body.review_status != "pending" else None
    v.reviewed_at = datetime.datetime.utcnow() if body.review_status != "pending" else None
    db.commit()
    return {"id": v.id, "review_status": v.review_status}

@router.get("/violations/{violation_id}/evidence/{kind}")
def violation_evidence(violation_id: int, kind: Literal["head", "subject", "context"],
                       db: Session = Depends(get_db)) -> FileResponse:
    """FR-29: evidence is served only through this authenticated endpoint."""
    v = db.query(HelmetViolation).filter(HelmetViolation.id == violation_id).first()
    if v is None:
        raise HTTPException(status_code=404, detail="Violation not found")
    path = getattr(v, f"{kind}_path")
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail="No evidence stored (or it has expired)")
    return FileResponse(path, media_type="image/jpeg")

@router.delete("/violations")
def delete_violations(camera_id: int | None = None, lane: str | None = None, review_status: ReviewFilter | None = None,
                      start_time: str | None = None, end_time: str | None = None, db: Session = Depends(get_db)) -> dict:
    """Irreversible, same contract as DELETE /api/speed-records: no filter =
    everything; a bad filter value is rejected with 422 before anything is
    deleted, never silently treated as 'no filter'."""
    records = [v for v, _ in _filtered(db, camera_id, lane, review_status, start_time, end_time).all()]
    deleted_files = 0
    for v in records:
        for kind in EVIDENCE_KINDS:
            path = getattr(v, f"{kind}_path")
            if not path:
                continue
            try:
                if Path(path).exists():
                    Path(path).unlink()
                    deleted_files += 1
            except OSError:
                logger.exception("Failed to delete helmet evidence %s for violation %s", path, v.id)
    ids = [v.id for v in records]
    for i in range(0, len(ids), DELETE_CHUNK_SIZE):
        db.query(HelmetViolation).filter(HelmetViolation.id.in_(ids[i:i + DELETE_CHUNK_SIZE])).delete(synchronize_session=False)
    db.commit()
    return {"deleted_violations": len(ids), "deleted_evidence_files": deleted_files}

def _to_item(v: HelmetViolation, camera_name: str) -> dict:
    return {
        "id": v.id, "camera_id": v.camera_id, "camera_name": camera_name,
        "lane": v.lane, "role": v.role,
        "detection_confidence": round(v.detection_confidence, 3) if v.detection_confidence is not None else None,
        "vote_ratio": round(v.vote_ratio, 2) if v.vote_ratio is not None else None,
        "n_frames": v.n_frames, "model_version": v.model_version,
        "captured_at": v.captured_at.isoformat() + "Z" if v.captured_at else None,
        "review_status": v.review_status,
        "reviewed_at": v.reviewed_at.isoformat() + "Z" if v.reviewed_at else None,
        "has_evidence": {k: bool(getattr(v, f"{k}_path")) for k in EVIDENCE_KINDS},
    }

def _parse_time(name: str, value: str) -> datetime.datetime:
    try:
        parsed = datetime.datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"{name} must be an ISO 8601 datetime, got {value!r}")
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return parsed
