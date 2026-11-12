# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Any
from datetime import datetime

class CalibrationBase(BaseModel):
    image_points: List[List[int]]
    world_width_m: float
    world_height_m: float
    entry_line: List[List[int]]
    exit_line: List[List[int]]
    frame_width: Optional[int] = None
    frame_height: Optional[int] = None

class CalibrationCreate(CalibrationBase):
    pass

class CalibrationResponse(CalibrationBase):
    id: int
    camera_id: int
    version: int
    homography_matrix: Optional[Any] = None
    zone_distance_m: Optional[float] = None
    reprojection_error_px: Optional[float] = None
    reference_frame_path: Optional[str] = None
    is_active: bool
    created_at: datetime
    created_by: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)
