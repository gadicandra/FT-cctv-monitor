# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Retention settings (FR-17): "configured values are surfaced in the
admin UI, not buried in a config file."
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_current_user, require_developer
from backend.app.db.database import get_db
from backend.app.schemas.settings import RetentionSettingsResponse, RetentionSettingsUpdate
from backend.app.services import retention_service

# Pilot-scope auth (M1.6 addendum): see cameras.py's router for the
# reasoning -- retention configuration is not public.
router = APIRouter(prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_developer)])


@router.get("", response_model=RetentionSettingsResponse)
def get_settings(db: Session = Depends(get_db)):
    return retention_service.get_or_create_settings(db)


@router.put("", response_model=RetentionSettingsResponse)
def update_settings(body: RetentionSettingsUpdate, db: Session = Depends(get_db)):
    return retention_service.update_settings(
        db, body.snapshot_retention_days, body.speed_record_retention_days
    )
