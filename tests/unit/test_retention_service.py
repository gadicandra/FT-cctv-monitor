# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for retention settings and cleanup (FR-17)."""
import datetime
import unittest

from backend.app.db.database import SessionLocal
from backend.app.db.models import Calibration, Camera, ProcessingSession, RetentionSettings, SpeedRecord
from backend.app.services import retention_service
from backend.app.services.snapshot_service import (
    DEFAULT_SNAPSHOT_RETENTION_DAYS,
    DEFAULT_SPEED_RECORD_RETENTION_DAYS,
)


class TestRetentionSettings(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.db.query(RetentionSettings).filter(
            RetentionSettings.id == retention_service.SETTINGS_ROW_ID
        ).delete()
        self.db.commit()

    def tearDown(self):
        self.db.query(RetentionSettings).filter(
            RetentionSettings.id == retention_service.SETTINGS_ROW_ID
        ).delete()
        self.db.commit()
        self.db.close()

    def test_get_or_create_settings_creates_defaults(self):
        settings = retention_service.get_or_create_settings(self.db)
        self.assertEqual(settings.snapshot_retention_days, DEFAULT_SNAPSHOT_RETENTION_DAYS)
        self.assertEqual(settings.speed_record_retention_days, DEFAULT_SPEED_RECORD_RETENTION_DAYS)

    def test_get_or_create_settings_is_idempotent(self):
        first = retention_service.get_or_create_settings(self.db)
        second = retention_service.get_or_create_settings(self.db)
        self.assertEqual(first.id, second.id)
        self.assertEqual(
            self.db.query(RetentionSettings).count(), 1,
            "a second call must not create a second row",
        )

    def test_update_settings_persists_new_values(self):
        retention_service.update_settings(self.db, snapshot_retention_days=7, speed_record_retention_days=90)
        reloaded = retention_service.get_or_create_settings(self.db)
        self.assertEqual(reloaded.snapshot_retention_days, 7)
        self.assertEqual(reloaded.speed_record_retention_days, 90)


class TestRunCleanup(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.db.query(RetentionSettings).filter(
            RetentionSettings.id == retention_service.SETTINGS_ROW_ID
        ).delete()
        retention_service.update_settings(self.db, snapshot_retention_days=30, speed_record_retention_days=30)

        self.camera = Camera(
            name="test_retention_camera", source_type="file", source_url="datasets/videos/x.mp4",
            speed_limit_kmh=30, direction_a_label="a", direction_b_label="b",
        )
        self.db.add(self.camera)
        self.db.commit()
        self.db.refresh(self.camera)

        self.calibration = Calibration(camera_id=self.camera.id, version=1, is_active=True)
        self.db.add(self.calibration)
        self.db.commit()
        self.db.refresh(self.calibration)

        self.session = ProcessingSession(camera_id=self.camera.id, calibration_id=self.calibration.id)
        self.db.add(self.session)
        self.db.commit()
        self.db.refresh(self.session)

    def tearDown(self):
        self.db.query(SpeedRecord).filter(SpeedRecord.camera_id == self.camera.id).delete()
        self.db.query(ProcessingSession).filter(ProcessingSession.id == self.session.id).delete()
        self.db.query(Calibration).filter(Calibration.id == self.calibration.id).delete()
        self.db.query(Camera).filter(Camera.id == self.camera.id).delete()
        self.db.query(RetentionSettings).filter(
            RetentionSettings.id == retention_service.SETTINGS_ROW_ID
        ).delete()
        self.db.commit()
        self.db.close()

    def _make_record(self, created_at: datetime.datetime) -> SpeedRecord:
        record = SpeedRecord(
            camera_id=self.camera.id,
            session_id=self.session.id,
            calibration_id=self.calibration.id,
            track_id=1,
            vehicle_class="car",
            speed_kmh=40.0,
            direction="a",
            elapsed_seconds=1.0,
            zone_distance_m=14.0,
            applied_speed_limit_kmh=30,
            is_overspeed=True,
            created_at=created_at,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def test_deletes_only_speed_records_past_retention(self):
        now = datetime.datetime(2026, 1, 1)
        old_record_id = self._make_record(created_at=now - datetime.timedelta(days=31)).id
        recent_record_id = self._make_record(created_at=now - datetime.timedelta(days=1)).id

        result = retention_service.run_cleanup(self.db, now=now)

        self.assertEqual(result["deleted_speed_records"], 1)
        remaining_ids = {
            r.id for r in self.db.query(SpeedRecord).filter(SpeedRecord.camera_id == self.camera.id)
        }
        self.assertNotIn(old_record_id, remaining_ids)
        self.assertIn(recent_record_id, remaining_ids)


if __name__ == "__main__":
    unittest.main()
