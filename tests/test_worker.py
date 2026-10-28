# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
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


@unittest.skipUnless(DTNTF_CONFIG_PATH.exists(), "configs/cameras/dtntf.json not found")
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
