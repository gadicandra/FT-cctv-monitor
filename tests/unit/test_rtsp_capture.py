# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for RTSPCapture (FR-24): reconnect/backoff and credential
redaction, exercised against a fake stream -- no real camera involved.
"""
import logging
import unittest

from vision.video.capture import RTSPCapture, RTSPConnectionError


class _FakeCvCapture:
    """Stands in for cv2.VideoCapture. is_open is fixed at construction,
    matching how a real cv2.VideoCapture behaves -- isOpened() doesn't
    change after the fact, you have to construct a new one."""

    def __init__(self, is_open: bool):
        self._is_open = is_open
        self.released = False

    def isOpened(self) -> bool:
        return self._is_open

    def read(self):
        if self._is_open:
            return True, "a-fake-frame"
        return False, None

    def get(self, prop) -> float:
        return 30.0

    def release(self) -> None:
        self.released = True


def _opener_sequence(open_flags: list[bool]):
    """Returns an opener function that yields one _FakeCvCapture per call,
    open-ness taken from open_flags in order (repeats the last flag if
    called more times than the list has entries)."""
    calls = {"count": 0}

    def opener(url: str) -> _FakeCvCapture:
        index = min(calls["count"], len(open_flags) - 1)
        calls["count"] += 1
        return _FakeCvCapture(open_flags[index])

    return opener


class TestRTSPCaptureConnect(unittest.TestCase):
    def test_connects_when_the_stream_is_open(self):
        cap = RTSPCapture("rtsp://user:pass@192.0.2.10:554/stream1", opener=_opener_sequence([True]))
        self.assertEqual(cap.read(), "a-fake-frame")

    def test_raises_when_the_stream_never_opens(self):
        with self.assertRaises(RTSPConnectionError):
            RTSPCapture("rtsp://user:pass@192.0.2.10:554/stream1", opener=_opener_sequence([False]))


class TestRedactedHost(unittest.TestCase):
    def test_strips_credentials_from_the_url(self):
        cap = RTSPCapture("rtsp://admin:s3cret@192.0.2.10:554/stream1", opener=_opener_sequence([True]))
        self.assertEqual(cap.redacted_host, "192.0.2.10:554")
        self.assertNotIn("s3cret", cap.redacted_host)
        self.assertNotIn("admin", cap.redacted_host)

    def test_handles_a_url_with_no_port(self):
        cap = RTSPCapture("rtsp://admin:s3cret@192.0.2.10/stream1", opener=_opener_sequence([True]))
        self.assertEqual(cap.redacted_host, "192.0.2.10")


class TestReconnectWithBackoff(unittest.TestCase):
    def test_returns_true_once_reconnected(self):
        opener = _opener_sequence([True, False, True])
        cap = RTSPCapture("rtsp://user:pass@192.0.2.10/stream1", opener=opener)
        cap._sleep = lambda _seconds: None
        cap._opener = opener

        self.assertTrue(cap.reconnect_with_backoff())

    def test_stop_check_interrupts_and_returns_false(self):
        # Always-down opener -- if stop_check didn't interrupt it, this
        # would loop forever.
        opener = _opener_sequence([True, False])
        cap = RTSPCapture("rtsp://user:pass@192.0.2.10/stream1", opener=opener)
        cap._sleep = lambda _seconds: None
        cap._opener = opener

        attempts = {"count": 0}

        def stop_after_two_attempts() -> bool:
            attempts["count"] += 1
            return attempts["count"] > 2

        self.assertFalse(cap.reconnect_with_backoff(stop_check=stop_after_two_attempts))

    def test_retries_until_the_stream_is_open_again(self):
        opener = _opener_sequence([True, False, False, True])
        cap = RTSPCapture("rtsp://user:pass@192.0.2.10/stream1", opener=opener)

        sleeps: list[float] = []
        cap._sleep = sleeps.append
        cap._opener = opener

        cap.reconnect_with_backoff()

        self.assertEqual(cap.read(), "a-fake-frame")
        self.assertEqual(len(sleeps), 3, "should have slept once per failed attempt before the successful one")

    def test_backoff_doubles_each_attempt_up_to_the_ceiling(self):
        # Index 0 is consumed by the constructor's own successful connect;
        # reconnect_with_backoff then needs 7 more calls (6 failures, then
        # the 7th succeeds) to land on the True at the end of this list.
        opener = _opener_sequence([True] + [False] * 6 + [True])
        cap = RTSPCapture(
            "rtsp://user:pass@192.0.2.10/stream1",
            backoff_ceiling_seconds=5.0,
            opener=opener,
        )

        sleeps: list[float] = []
        cap._sleep = sleeps.append
        cap._opener = opener

        cap.reconnect_with_backoff()

        self.assertEqual(sleeps, [1, 2, 4, 5, 5, 5, 5])

    def test_never_logs_the_raw_url_or_credentials(self):
        opener = _opener_sequence([True, False, True])
        cap = RTSPCapture("rtsp://admin:s3cret@192.0.2.10/stream1", opener=opener)
        cap._sleep = lambda _seconds: None
        cap._opener = opener

        with self.assertLogs("vision.video.capture", level="INFO") as captured:
            cap.reconnect_with_backoff()

        for message in captured.output:
            self.assertNotIn("s3cret", message)
            self.assertNotIn("admin", message)
            self.assertNotIn(cap.rtsp_url, message)


if __name__ == "__main__":
    unittest.main()
