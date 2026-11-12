# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Smoke test for backend.app.services.worker.CVWorker (FR-22/FR-23).

Runs the real DTNTF config against the real model and video file -- this is
an integration-style test, not a unit test, and takes several seconds.
"""
import json
import time
import unittest
from pathlib import Path

from backend.app.services.worker import CVWorker

REPO_ROOT = Path(__file__).resolve().parent.parent
DTNTF_CONFIG_PATH = REPO_ROOT / "configs" / "cameras" / "dtntf.json"


_VIDEO = Path(__file__).resolve().parents[1] / "datasets/videos/Video_DTNTF_3.mp4"
_NEEDS_VIDEO = unittest.skipUnless(_VIDEO.exists(), "test footage datasets/videos/Video_DTNTF_3.mp4 is not in the repository (videos are never committed)")


@unittest.skipUnless(DTNTF_CONFIG_PATH.exists(), "configs/cameras/dtntf.json not found")
@_NEEDS_VIDEO
class TestCVWorkerSmoke(unittest.TestCase):
    def test_start_run_stop(self) -> None:
        camera_config = json.loads(DTNTF_CONFIG_PATH.read_text())
        worker = CVWorker(camera_config)

        worker.start()
        try:
            # 3s was the spec, but YOLO model load + first inference alone
            # takes ~3s on this machine (measured), which made a literal 3s
            # sleep flaky -- padded to 6s so the first frame has reliably
            # landed before we assert on it.
            time.sleep(6)

            status = worker.get_status()
            self.assertEqual(status["status"], "running", msg=f"status was {status!r}")

            frame = worker.get_frame()
            self.assertIsInstance(frame, bytes)
            self.assertGreater(len(frame), 0)
        finally:
            worker.stop()

        status = worker.get_status()
        self.assertEqual(status["status"], "stopped", msg=f"status was {status!r}")


if __name__ == "__main__":
    unittest.main()
