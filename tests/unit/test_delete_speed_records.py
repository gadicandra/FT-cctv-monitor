# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit test for the bulk speed-records delete endpoint logic (all, or filtered).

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

from fastapi import HTTPException

from backend.app.api.records import delete_speed_records
from backend.app.db.database import Base
from backend.app.db.models import Calibration, Camera, ProcessingSession, SpeedRecord


class TestDeleteSpeedRecords(unittest.TestCase):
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

    def _make_record(
        self, snapshot_path: str | None, speed_kmh: float = 40.0, vehicle_class: str = "car", is_overspeed: bool = True
    ) -> SpeedRecord:
        record = SpeedRecord(
            camera_id=self.camera_id,
            session_id=self.session_id,
            calibration_id=self.calibration_id,
            track_id=1,
            vehicle_class=vehicle_class,
            speed_kmh=speed_kmh,
            direction="a",
            elapsed_seconds=1.0,
            zone_distance_m=14.0,
            applied_speed_limit_kmh=30,
            is_overspeed=is_overspeed,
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

        result = delete_speed_records(db=self.db)

        self.assertEqual(result["deleted_records"], 3)
        self.assertEqual(result["deleted_snapshot_files"], 2)
        self.assertEqual(self.db.query(SpeedRecord).count(), 0)
        self.assertFalse(Path(snap_a).exists())
        self.assertFalse(Path(snap_b).exists())

    def test_missing_snapshot_file_does_not_error_or_count(self):
        self._make_record(snapshot_path=str(Path(self.tmpdir.name) / "already-gone.jpg"))

        result = delete_speed_records(db=self.db)

        self.assertEqual(result["deleted_records"], 1)
        self.assertEqual(result["deleted_snapshot_files"], 0)
        self.assertEqual(self.db.query(SpeedRecord).count(), 0)

    def test_empty_table_is_a_no_op_not_an_error(self):
        result = delete_speed_records(db=self.db)

        self.assertEqual(result["deleted_records"], 0)
        self.assertEqual(result["deleted_snapshot_files"], 0)

    def test_filtered_delete_removes_only_matching_records_and_their_files(self):
        slow = self._make_record(snapshot_path=None, speed_kmh=20.0, is_overspeed=False)
        fast_snap = self._make_snapshot_file("fast.jpg")
        fast = self._make_record(snapshot_path=fast_snap, speed_kmh=60.0)
        other_snap = self._make_snapshot_file("mid.jpg")
        mid = self._make_record(snapshot_path=other_snap, speed_kmh=45.0)

        slow_id, fast_id, mid_id = slow.id, fast.id, mid.id

        result = delete_speed_records(db=self.db, speed_min=50.0)

        self.assertEqual(result["deleted_records"], 1)
        self.assertEqual(result["deleted_snapshot_files"], 1)
        remaining = {r.id for r in self.db.query(SpeedRecord)}
        self.assertEqual(remaining, {slow_id, mid_id})
        self.assertNotIn(fast_id, remaining)
        self.assertFalse(Path(fast_snap).exists())
        self.assertTrue(Path(other_snap).exists())

    def test_filters_combine(self):
        self._make_record(snapshot_path=None, speed_kmh=60.0, vehicle_class="car")
        moto = self._make_record(snapshot_path=None, speed_kmh=60.0, vehicle_class="motorcycle")

        moto_id = moto.id

        result = delete_speed_records(db=self.db, vehicle_class="motorcycle", speed_min=50.0)

        self.assertEqual(result["deleted_records"], 1)
        remaining = {r.id for r in self.db.query(SpeedRecord)}
        self.assertNotIn(moto_id, remaining)
        self.assertEqual(len(remaining), 1)

    def test_filter_matching_nothing_deletes_nothing(self):
        self._make_record(snapshot_path=None, speed_kmh=40.0)

        result = delete_speed_records(db=self.db, speed_min=200.0)

        self.assertEqual(result["deleted_records"], 0)
        self.assertEqual(self.db.query(SpeedRecord).count(), 1)

    def test_invalid_filter_is_rejected_not_treated_as_no_filter(self):
        self._make_record(snapshot_path=None)

        with self.assertRaises(HTTPException) as ctx:
            delete_speed_records(db=self.db, start_time="not-a-date")

        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(self.db.query(SpeedRecord).count(), 1)

    def test_more_records_than_one_delete_chunk(self):
        for _ in range(1100):
            self._make_record(snapshot_path=None)

        result = delete_speed_records(db=self.db)

        self.assertEqual(result["deleted_records"], 1100)
        self.assertEqual(self.db.query(SpeedRecord).count(), 0)


if __name__ == "__main__":
    unittest.main()
