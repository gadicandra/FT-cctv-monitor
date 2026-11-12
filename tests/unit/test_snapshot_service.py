# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for snapshot storage and expiry (FR-16/FR-17)."""
import datetime
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services import snapshot_service


class TestDeleteExpiredSnapshots(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.storage_dir = Path(self._tmpdir.name)
        self._patcher = mock.patch.object(snapshot_service, "SNAPSHOT_STORAGE_DIR", self.storage_dir)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()
        self._tmpdir.cleanup()

    def _make_file(self, name: str, age_days: int) -> Path:
        path = self.storage_dir / name
        path.write_bytes(b"not a real jpeg, just needs to exist")
        old_time = (datetime.datetime.now() - datetime.timedelta(days=age_days)).timestamp()
        os.utime(path, (old_time, old_time))
        return path

    def test_deletes_only_files_older_than_retention(self):
        old_file = self._make_file("old.jpg", age_days=31)
        recent_file = self._make_file("recent.jpg", age_days=1)

        deleted_count = snapshot_service.delete_expired_snapshots(retention_days=30)

        self.assertEqual(deleted_count, 1)
        self.assertFalse(old_file.exists())
        self.assertTrue(recent_file.exists())

    def test_returns_zero_when_storage_dir_does_not_exist(self):
        self._patcher.stop()
        self._tmpdir.cleanup()
        self._patcher = mock.patch.object(
            snapshot_service, "SNAPSHOT_STORAGE_DIR", self.storage_dir / "does-not-exist"
        )
        self._patcher.start()

        self.assertEqual(snapshot_service.delete_expired_snapshots(retention_days=30), 0)

    def test_save_snapshot_failure_returns_none_instead_of_raising(self):
        # A plain file where a directory component needs to be makes
        # mkdir(parents=True) fail -- simulates a storage failure without
        # needing real disk pressure, and without disturbing self.storage_dir
        # itself (tearDown still needs to clean that up as a real directory).
        blocker = self.storage_dir / "blocked"
        blocker.write_text("not a directory")
        self._patcher.stop()
        self._patcher = mock.patch.object(snapshot_service, "SNAPSHOT_STORAGE_DIR", blocker / "nested")
        self._patcher.start()

        result = snapshot_service.save_snapshot(session_id=1, track_id=1, annotated_frame=None)
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
