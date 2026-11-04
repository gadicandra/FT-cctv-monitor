# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Literal, Optional
from datetime import datetime

# PRD FR-01 validation: name 1-100 chars, source_type in {rtsp, file},
# speed_limit_kmh integer 5-150 -- required for a speed camera only. A helmet
# camera (FR-27) has no speed limit or direction labels; they are rejected
# rather than silently stored, so a helmet row never carries a number that
# looks meaningful and isn't.
class CameraBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    location: Optional[str] = None
    source_type: Literal["rtsp", "file"]
    source_url: Optional[str] = None
    credential_ref: Optional[str] = None
    speed_limit_kmh: Optional[int] = Field(None, ge=5, le=150)
    direction_a_label: Optional[str] = None
    direction_b_label: Optional[str] = None
    # PRD §6.9 / FR-27: set to a portal to make this a helmet camera.
    helmet_portal: Optional[Literal["MSK", "KEL"]] = None

    @model_validator(mode="after")
    def _speed_fields_match_analytic(self):
        if self.helmet_portal is None and self.speed_limit_kmh is None:
            raise ValueError("speed_limit_kmh is required for a speed camera")
        if self.helmet_portal is not None and (
            self.speed_limit_kmh is not None or self.direction_a_label or self.direction_b_label
        ):
            raise ValueError("a helmet camera has no speed limit or direction labels")
        return self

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
    helmet_portal: Optional[Literal["MSK", "KEL"]] = None

# FR-01: "No RTSP password is ever returned in any API response." source_url
# (which may embed rtsp://user:pass@host) and credential_ref are never
# echoed back -- only the host is exposed, for display, as source_host.
class CameraResponse(BaseModel):
    id: int
    name: str
    location: Optional[str] = None
    source_type: str
    source_host: Optional[str] = None
    speed_limit_kmh: Optional[int] = None
    direction_a_label: Optional[str] = None
    direction_b_label: Optional[str] = None
    helmet_portal: Optional[str] = None
    status: str
    is_deleted: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
