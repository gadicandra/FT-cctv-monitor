from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from backend.app.db.database import get_db
from backend.app.db.models import Calibration
from backend.app.schemas.calibration import CalibrationCreate, CalibrationResponse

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
