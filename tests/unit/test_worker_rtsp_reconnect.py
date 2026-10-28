# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Unit test for CVWorker's RTSP-outage status bookkeeping (FR-24).

Doesn't load a real model or open a real capture -- _process_loop is
swapped out to simulate the one scenario that's easy to get wrong and
hard to catch by inspection: stop() landing while status is "error"
mid-reconnect must still end at "stopped", not leave status stuck at
"error" forever. The reconnect/backoff mechanism itself is covered by
tests/unit/test_rtsp_capture.py; the real end-to-end RTSP path is
verified manually against the live camera (see docs/progress.md's
M1.6 section).
"""
import unittest

from backend.app.services.worker import CVWorker


class TestStopDuringRTSPOutage(unittest.TestCase):
    def test_stop_during_reconnect_ends_status_stopped_not_error(self):
        worker = CVWorker(camera_config={"camera_name": "test"})
        worker._db_session_id = None  # normally set by start(), never called here
        worker._status = "error"
        worker._error_message = "RTSP stream lost; reconnecting"
        worker._stop_event.set()  # as if stop() had already been called

        worker._process_loop = lambda geometry: None  # simulates the early return

        worker._run(geometry=(None, None, None, None))

        self.assertEqual(worker._status, "stopped")

    def test_a_real_error_with_no_stop_requested_stays_error(self):
        worker = CVWorker(camera_config={"camera_name": "test"})
        worker._db_session_id = None  # normally set by start(), never called here

        def raise_error(geometry):
            raise RuntimeError("something genuinely broke")

        worker._process_loop = raise_error

        worker._run(geometry=(None, None, None, None))

        self.assertEqual(worker._status, "error")
        self.assertIn("something genuinely broke", worker._error_message)


if __name__ == "__main__":
    unittest.main()
