# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import List

from backend.app.api.dependencies import get_current_user, require_developer
from backend.app.db.database import get_db
from backend.app.db.models import Calibration, Camera
from backend.app.schemas.calibration import CalibrationCreate, CalibrationResponse
from backend.app.services.calibration_service import CalibrationValidationError, validate_and_compute
from backend.app.services.frame_capture_service import (
    FrameCaptureError,
    capture_reference_frame,
    get_reference_frame_path,
)

# Pilot-scope auth (M1.6 addendum): see cameras.py's router for the
# reasoning -- calibration data is not public.
router = APIRouter(
    prefix="/api/cameras/{camera_id}/calibrations", tags=["calibrations"], dependencies=[Depends(require_developer)]
)


def _get_camera_or_404(camera_id: int, db: Session) -> Camera:
    camera = db.query(Camera).filter(Camera.id == camera_id, Camera.is_deleted == False).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    return camera


@router.post("/reference-frame")
def capture_camera_reference_frame(camera_id: int, db: Session = Depends(get_db)) -> dict:
    """FR-05: grab a still frame from the camera's source for the calibration canvas."""
    camera = _get_camera_or_404(camera_id, db)
    try:
        _, width, height = capture_reference_frame(
            camera.id, camera.source_type, camera.source_url, camera.credential_ref
        )
    except FrameCaptureError as e:
        raise HTTPException(status_code=422, detail=str(e))

    return {
        "reference_frame_url": f"/api/cameras/{camera_id}/calibrations/reference-frame",
        "frame_width": width,
        "frame_height": height,
    }


@router.get("/reference-frame")
def get_camera_reference_frame(camera_id: int, db: Session = Depends(get_db)) -> FileResponse:
    """FR-05: redisplay the most recently captured reference frame."""
    _get_camera_or_404(camera_id, db)
    path = get_reference_frame_path(camera_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="No reference frame captured yet -- POST this same URL first")
    return FileResponse(path, media_type="image/jpeg")


@router.get("/active", response_model=CalibrationResponse)
def get_active_calibration(camera_id: int, db: Session = Depends(get_db)):
    cal = db.query(Calibration).filter(
        Calibration.camera_id == camera_id,
        Calibration.is_active == True
    ).first()
    if not cal:
        raise HTTPException(status_code=404, detail="No active calibration found")
    return cal

@router.post("", response_model=CalibrationResponse)
def create_calibration(camera_id: int, cal_in: CalibrationCreate, db: Session = Depends(get_db)):
    # FR-06/FR-08 acceptance: validate and compute the homography, its
    # reprojection error, and the zone distance -- see calibration_service
    # for what's checked and why the "diagonal sanity check" is skipped.
    try:
        homography_matrix, max_reprojection_error_px, zone_distance_m = validate_and_compute(
            cal_in.image_points, cal_in.world_width_m, cal_in.world_height_m, cal_in.entry_line, cal_in.exit_line
        )
    except CalibrationValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # Deactivate existing active calibration
    existing_active = db.query(Calibration).filter(
        Calibration.camera_id == camera_id,
        Calibration.is_active == True
    ).first()

    new_version = 1
    if existing_active:
        existing_active.is_active = False
        new_version = existing_active.version + 1

    # FR-05: link this calibration to whichever reference frame is
    # currently on disk for the camera, if one was ever captured.
    frame_path = get_reference_frame_path(camera_id)
    reference_frame_path = str(frame_path) if frame_path.exists() else None

    db_cal = Calibration(
        camera_id=camera_id,
        version=new_version,
        is_active=True,
        homography_matrix=homography_matrix,
        zone_distance_m=zone_distance_m,
        reprojection_error_px=max_reprojection_error_px,
        reference_frame_path=reference_frame_path,
        **cal_in.model_dump()
    )
    db.add(db_cal)

    # FR-04: a camera with a freshly-saved valid calibration is no longer
    # "unconfigured". Only bump it up from unconfigured/error -- a camera
    # already "running" or "degraded" is mid-session and shouldn't be
    # silently downgraded by a recalibration request.
    camera = _get_camera_or_404(camera_id, db)
    if camera.status in ("unconfigured", "error"):
        camera.status = "calibrated"

    try:
        db.commit()
        db.refresh(db_cal)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    return db_cal
