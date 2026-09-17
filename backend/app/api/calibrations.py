from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from backend.app.db.database import get_db
from backend.app.db.models import Calibration
from backend.app.schemas.calibration import CalibrationCreate, CalibrationResponse
from backend.app.services.calibration_service import CalibrationValidationError, validate_and_compute

router = APIRouter(prefix="/api/cameras/{camera_id}/calibrations", tags=["calibrations"])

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

    db_cal = Calibration(
        camera_id=camera_id,
        version=new_version,
        is_active=True,
        homography_matrix=homography_matrix,
        zone_distance_m=zone_distance_m,
        reprojection_error_px=max_reprojection_error_px,
        **cal_in.model_dump()
    )
    db.add(db_cal)
    try:
        db.commit()
        db.refresh(db_cal)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    return db_cal
