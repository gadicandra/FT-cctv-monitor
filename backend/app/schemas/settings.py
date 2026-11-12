# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
from pydantic import BaseModel, Field


class RetentionSettingsResponse(BaseModel):
    snapshot_retention_days: int
    speed_record_retention_days: int

    class Config:
        from_attributes = True


class RetentionSettingsUpdate(BaseModel):
    snapshot_retention_days: int = Field(..., ge=1)
    speed_record_retention_days: int = Field(..., ge=1)
