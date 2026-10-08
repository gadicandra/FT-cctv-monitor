"""Unit test for the bulk "delete all speed records" endpoint logic.

Deliberately does NOT go through TestClient(app) against the shared dev
database the way other integration tests do -- this endpoint wipes the
entire speed_records table, and the shared database used by the rest of
the test suite holds real monitoring history. Instead this exercises the
actual route function directly against a throwaway, in-memory SQLite
database, so there is zero risk to real data no matter what the function
does.
"""
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.api.records import delete_all_speed_records
from backend.app.db.database import Base
from backend.app.db.models import Calibration, Camera, ProcessingSession, SpeedRecord


class TestDeleteAllSpeedRecords(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()

        self.tmpdir = tempfile.TemporaryDirectory()

        camera = Camera(
            name="test_delete_all_camera", source_type="file", source_url="datasets/videos/x.mp4",
            speed_limit_kmh=30, direction_a_label="a", direction_b_label="b",
        )
        self.db.add(camera)
        self.db.commit()
        self.db.refresh(camera)

        calibration = Calibration(camera_id=camera.id, version=1, is_active=True)
        self.db.add(calibration)
        self.db.commit()
        self.db.refresh(calibration)

        session = ProcessingSession(camera_id=camera.id, calibration_id=calibration.id)
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)

        self.camera_id = camera.id
        self.session_id = session.id
        self.calibration_id = calibration.id

    def tearDown(self):
        self.db.close()
        self.tmpdir.cleanup()

    def _make_record(self, snapshot_path: str | None) -> SpeedRecord:
        record = SpeedRecord(
            camera_id=self.camera_id,
            session_id=self.session_id,
            calibration_id=self.calibration_id,
            track_id=1,
            vehicle_class="car",
            speed_kmh=40.0,
            direction="a",
            elapsed_seconds=1.0,
            zone_distance_m=14.0,
            applied_speed_limit_kmh=30,
            is_overspeed=True,
            snapshot_path=snapshot_path,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def _make_snapshot_file(self, name: str) -> str:
        path = Path(self.tmpdir.name) / name
        path.write_bytes(b"not a real jpeg, just needs to exist")
        return str(path)

    def test_deletes_all_records_and_their_snapshot_files(self):
        snap_a = self._make_snapshot_file("a.jpg")
        snap_b = self._make_snapshot_file("b.jpg")
        self._make_record(snapshot_path=snap_a)
        self._make_record(snapshot_path=snap_b)
        self._make_record(snapshot_path=None)  # non-overspeed record, no snapshot

        result = delete_all_speed_records(db=self.db)

        self.assertEqual(result["deleted_records"], 3)
        self.assertEqual(result["deleted_snapshot_files"], 2)
        self.assertEqual(self.db.query(SpeedRecord).count(), 0)
        self.assertFalse(Path(snap_a).exists())
        self.assertFalse(Path(snap_b).exists())

    def test_missing_snapshot_file_does_not_error_or_count(self):
        self._make_record(snapshot_path=str(Path(self.tmpdir.name) / "already-gone.jpg"))

        result = delete_all_speed_records(db=self.db)

        self.assertEqual(result["deleted_records"], 1)
        self.assertEqual(result["deleted_snapshot_files"], 0)
        self.assertEqual(self.db.query(SpeedRecord).count(), 0)

    def test_empty_table_is_a_no_op_not_an_error(self):
        result = delete_all_speed_records(db=self.db)

        self.assertEqual(result["deleted_records"], 0)
        self.assertEqual(result["deleted_snapshot_files"], 0)


if __name__ == "__main__":
    unittest.main()
