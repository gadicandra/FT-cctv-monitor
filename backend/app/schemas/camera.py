# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal, Optional
from datetime import datetime

# PRD FR-01 validation: name 1-100 chars, source_type in {rtsp, file},
# speed_limit_kmh integer 5-150.
class CameraBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    location: Optional[str] = None
    source_type: Literal["rtsp", "file"]
    source_url: Optional[str] = None
    credential_ref: Optional[str] = None
    speed_limit_kmh: int = Field(..., ge=5, le=150)
    direction_a_label: Optional[str] = None
    direction_b_label: Optional[str] = None

class CameraCreate(CameraBase):
    pass

class CameraUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    location: Optional[str] = None
    source_type: Optional[Literal["rtsp", "file"]] = None
    source_url: Optional[str] = None
    credential_ref: Optional[str] = None
    speed_limit_kmh: Optional[int] = Field(None, ge=5, le=150)
    direction_a_label: Optional[str] = None
    direction_b_label: Optional[str] = None

# FR-01: "No RTSP password is ever returned in any API response." source_url
# (which may embed rtsp://user:pass@host) and credential_ref are never
# echoed back -- only the host is exposed, for display, as source_host.
class CameraResponse(BaseModel):
    id: int
    name: str
    location: Optional[str] = None
    source_type: str
    source_host: Optional[str] = None
    speed_limit_kmh: int
    direction_a_label: Optional[str] = None
    direction_b_label: Optional[str] = None
    status: str
    is_deleted: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
