# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""24/7 speed camera watchdog: retry limit, alert, recovery, manual stop."""
import datetime
import os
import unittest
from unittest import mock

os.environ["ALWAYS_ON_CAMERA_ID"] = "203"
from backend.app.services import watchdog as wd  # noqa: E402

T0 = datetime.datetime(2026, 12, 5, 8, 0)

class FakeManager:
    def __init__(self):
        self.state = {"status": "no_camera"}
        self.starts = 0
        self.fail_open = True

    def get_status(self):
        return self.state

    def start_camera(self, camera_id, db):
        self.starts += 1
        self.state = ({"status": "error", "camera_id": camera_id, "error_message": "Stream timeout"}
                      if self.fail_open else {"status": "running", "camera_id": camera_id})

    def stop_camera(self):
        self.state = {"status": "no_camera"}

def make():
    m = FakeManager()
    diska = mock.Mock(); diska.is_running.return_value = False
    w = wd.Watchdog(m, diska, lambda: mock.Mock())
    return w, m, diska

def run_until_due(w, now):
    """Advance to the next retry time and tick."""
    nxt = w._next_try if w._next_try > now else now
    w.tick(nxt)
    return nxt

def fail_until_alert(w, now):
    """Keep ticking (each attempt takes a start tick and a judge tick)
    until the alert is raised; returns the time of the last tick."""
    for _ in range(4 * wd.MAX_RETRIES):
        now = run_until_due(w, now + datetime.timedelta(seconds=1))
        if w.status()["alert"]:
            return now
    raise AssertionError("alert never raised")

class TestWatchdog(unittest.TestCase):
    def test_starts_the_camera_when_the_slot_is_free(self):
        w, m, _ = make()
        m.fail_open = False
        w.tick(T0)
        self.assertEqual(m.starts, 1)
        self.assertEqual(m.state["status"], "running")

    def test_alert_after_max_retries_then_keeps_trying_slowly(self):
        w, m, _ = make()
        w.tick(T0)                                   # attempt 1
        now = fail_until_alert(w, T0)
        self.assertEqual(w.status()["failures"], wd.MAX_RETRIES)
        s = w.status()
        self.assertTrue(s["alert"])
        self.assertGreaterEqual(s["failures"], wd.MAX_RETRIES)
        self.assertEqual(s["last_error"], "Stream timeout")
        gap = (w._next_try - now).total_seconds()
        self.assertEqual(gap, wd.SLOW_RETRY_SECONDS)   # still retrying, every 10 min
        starts = m.starts
        w.tick(now + datetime.timedelta(seconds=wd.SLOW_RETRY_SECONDS - 5))
        self.assertEqual(m.starts, starts)               # not before 10 min
        w.tick(now + datetime.timedelta(seconds=wd.SLOW_RETRY_SECONDS + 1))
        self.assertEqual(m.starts, starts + 1)

    def test_backoff_grows_before_the_limit(self):
        w, m, _ = make()
        w.tick(T0)
        w.tick(T0 + datetime.timedelta(seconds=1))   # judges attempt 1 as failed
        self.assertEqual((w._next_try - (T0 + datetime.timedelta(seconds=1))).total_seconds(), wd.FIRST_RETRY_SECONDS)
        self.assertEqual(m.starts, 1)                # not due yet: no second start

    def test_recovery_clears_the_alert(self):
        w, m, _ = make()
        w.tick(T0)
        now = fail_until_alert(w, T0)
        m.fail_open = False
        now = run_until_due(w, now + datetime.timedelta(seconds=1))
        self.assertEqual(m.state["status"], "running")
        w.tick(now + datetime.timedelta(seconds=wd.HEALTHY_AFTER_SECONDS + 1))
        self.assertFalse(w.status()["alert"])
        self.assertEqual(w.status()["failures"], 0)

    def test_manual_stop_and_diska_batch_are_left_alone(self):
        w, m, diska = make()
        w.pause()
        w.tick(T0)
        self.assertEqual(m.starts, 0)
        w.resume()
        diska.is_running.return_value = True
        w.tick(T0)
        self.assertEqual(m.starts, 0)

    def test_another_running_speed_camera_is_not_touched(self):
        w, m, _ = make()
        m.state = {"status": "running", "camera_id": 999}
        w.tick(T0)
        self.assertEqual(m.starts, 0)

    def test_disabled_without_camera_id(self):
        with mock.patch.dict(os.environ, {"ALWAYS_ON_CAMERA_ID": ""}):
            w = wd.Watchdog(FakeManager(), mock.Mock(), lambda: mock.Mock())
        self.assertFalse(w.status()["enabled"])
        w.start()
        self.assertIsNone(w._thread)

if __name__ == "__main__":
    unittest.main()
