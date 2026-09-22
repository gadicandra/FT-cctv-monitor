from pydantic import BaseModel, Field


class RetentionSettingsResponse(BaseModel):
    snapshot_retention_days: int
    speed_record_retention_days: int

    class Config:
        from_attributes = True


class RetentionSettingsUpdate(BaseModel):
    snapshot_retention_days: int = Field(..., ge=1)
    speed_record_retention_days: int = Field(..., ge=1)
