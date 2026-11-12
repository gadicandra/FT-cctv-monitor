# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Retention settings and cleanup (FR-17).

Snapshot files and their speed_records rows are cleaned up independently,
on their own configured periods -- a record survives its own snapshot's
deletion (the snapshot endpoint just starts 404ing once the file is gone,
see backend/app/api/records.py) and is only itself deleted once it is past
its own, longer retention period.
"""
import datetime

from sqlalchemy.orm import Session

from backend.app.db.models import HelmetViolation, RetentionSettings, SpeedRecord
from backend.app.services.helmet_evidence_service import delete_expired_helmet_evidence
from backend.app.services.snapshot_service import (
    DEFAULT_SNAPSHOT_RETENTION_DAYS,
    DEFAULT_SPEED_RECORD_RETENTION_DAYS,
    delete_expired_snapshots,
)

SETTINGS_ROW_ID = 1


def get_or_create_settings(db: Session) -> RetentionSettings:
    settings = db.query(RetentionSettings).filter(RetentionSettings.id == SETTINGS_ROW_ID).first()
    if settings is None:
        settings = RetentionSettings(
            id=SETTINGS_ROW_ID,
            snapshot_retention_days=DEFAULT_SNAPSHOT_RETENTION_DAYS,
            speed_record_retention_days=DEFAULT_SPEED_RECORD_RETENTION_DAYS,
        )
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def update_settings(db: Session, snapshot_retention_days: int, speed_record_retention_days: int) -> RetentionSettings:
    settings = get_or_create_settings(db)
    settings.snapshot_retention_days = snapshot_retention_days
    settings.speed_record_retention_days = speed_record_retention_days
    db.commit()
    db.refresh(settings)
    return settings


def run_cleanup(db: Session, now: datetime.datetime | None = None) -> dict:
    """Delete snapshot files and speed_records rows past their configured
    retention period. Returns a summary dict for the calling script to print."""
    settings = get_or_create_settings(db)
    now = now or datetime.datetime.utcnow()

    deleted_snapshot_files = delete_expired_snapshots(settings.snapshot_retention_days)

    cutoff = now - datetime.timedelta(days=settings.speed_record_retention_days)
    deleted_speed_records = db.query(SpeedRecord).filter(SpeedRecord.created_at < cutoff).delete()

    # FR-29: helmet evidence shows faces, so it takes the snapshot period,
    # not the record period; violation rows follow the record period.
    deleted_helmet_files = delete_expired_helmet_evidence(settings.snapshot_retention_days)
    deleted_helmet_violations = db.query(HelmetViolation).filter(HelmetViolation.created_at < cutoff).delete()
    db.commit()

    return {
        "deleted_snapshot_files": deleted_snapshot_files,
        "deleted_speed_records": deleted_speed_records,
        "deleted_helmet_evidence_files": deleted_helmet_files,
        "deleted_helmet_violations": deleted_helmet_violations,
    }
