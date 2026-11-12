# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FR-29: helmet evidence (it shows faces) is deleted on the snapshot
retention period; files inside the period, and anything that isn't a JPEG,
stay."""
import datetime
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services import helmet_evidence_service as svc

class TestHelmetEvidenceRetention(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patch = mock.patch.object(svc, "HELMET_EVIDENCE_DIR", self.root)
        self.patch.start()
        self.now = datetime.datetime(2026, 11, 9, tzinfo=datetime.timezone.utc)

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def _file(self, rel: str, age_days: int) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\xff\xd8x")
        t = (self.now - datetime.timedelta(days=age_days)).timestamp()
        os.utime(p, (t, t))
        return p

    def test_only_expired_jpegs_are_deleted(self):
        old = [self._file("2026-10-01/a_head.jpg", 39), self._file("2026-10-01/a_context.jpg", 39)]
        new = self._file("2026-11-08/b_head.jpg", 1)
        other = self._file("2026-10-01/notes.txt", 39)
        deleted = svc.delete_expired_helmet_evidence(30, now=self.now)
        self.assertEqual(deleted, 2)
        self.assertFalse(any(p.exists() for p in old))
        self.assertTrue(new.exists())
        self.assertTrue(other.exists())

    def test_missing_directory_is_not_an_error(self):
        self.patch.stop()
        with mock.patch.object(svc, "HELMET_EVIDENCE_DIR", self.root / "absent"):
            self.assertEqual(svc.delete_expired_helmet_evidence(30, now=self.now), 0)
        self.patch.start()

if __name__ == "__main__":
    unittest.main()
