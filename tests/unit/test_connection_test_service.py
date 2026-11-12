# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for FR-02 camera connection testing.

RTSP cases mock subprocess.run with the exact stderr text/behavior
observed against the real DTNTF camera -- no
network call in the automated suite.
"""
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services import connection_test_service as svc

RTSP_URL = "rtsps://192.0.2.10:7441/{credential}?enableSrtp"


def _completed(returncode: int, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=["ffprobe"], returncode=returncode, stdout=stdout, stderr=stderr)


_VIDEO = Path(__file__).resolve().parents[2] / "datasets/videos/Video_DTNTF_2.mp4"
_NEEDS_VIDEO = unittest.skipUnless(_VIDEO.exists(), "test footage datasets/videos/Video_DTNTF_2.mp4 is not in the repository (videos are never committed)")


class TestRTSPConnectionTest(unittest.TestCase):
    def setUp(self):
        os.environ["TEST_CONN_TOKEN"] = "abc123"

    def tearDown(self):
        os.environ.pop("TEST_CONN_TOKEN", None)

    def test_ok_result_parses_resolution_and_fps(self):
        stdout = "width=1280\nheight=720\nr_frame_rate=24/1\n"
        with mock.patch.object(svc.subprocess, "run", return_value=_completed(0, stdout=stdout)):
            result = svc.test_camera_connection("rtsp", RTSP_URL, "TEST_CONN_TOKEN")
        self.assertEqual(result, {"result": "ok", "width": 1280, "height": 720, "fps": 24.0})

    def test_no_route_to_host_is_unreachable(self):
        stderr = "[tcp @ 0x1] Connection to tcp://192.0.2.99:7441?timeout=5000000 failed: No route to host\n"
        with mock.patch.object(svc.subprocess, "run", return_value=_completed(1, stderr=stderr)):
            result = svc.test_camera_connection("rtsp", RTSP_URL, "TEST_CONN_TOKEN")
        self.assertEqual(result["result"], "unreachable")

    def test_connection_refused_is_unreachable(self):
        stderr = "Connection refused\n"
        with mock.patch.object(svc.subprocess, "run", return_value=_completed(1, stderr=stderr)):
            result = svc.test_camera_connection("rtsp", RTSP_URL, "TEST_CONN_TOKEN")
        self.assertEqual(result["result"], "unreachable")

    def test_rtsp_401_is_auth_failed(self):
        stderr = "method DESCRIBE failed: 401 Unauthorized\n"
        with mock.patch.object(svc.subprocess, "run", return_value=_completed(1, stderr=stderr)):
            result = svc.test_camera_connection("rtsp", RTSP_URL, "TEST_CONN_TOKEN")
        self.assertEqual(result["result"], "auth_failed")

    def test_unifi_bad_credential_pattern_is_reported_as_timeout(self):
        # The exact stderr text observed live against the real DTNTF
        # camera with a wrong token -- UniFi's RTSPS never sends a
        # distinguishable auth failure, see the module docstring.
        stderr = (
            "[tls @ 0x1] Error in the pull function.\n"
            "[tls @ 0x1] IO error: Connection timed out\n"
            "rtsps://192.0.2.10:7441/WRONGTOKEN?enableSrtp: Invalid data found when processing input\n"
        )
        with mock.patch.object(svc.subprocess, "run", return_value=_completed(1, stderr=stderr)):
            result = svc.test_camera_connection("rtsp", RTSP_URL, "TEST_CONN_TOKEN")
        self.assertEqual(result["result"], "timeout")

    def test_subprocess_timeout_expired_is_timeout(self):
        with mock.patch.object(
            svc.subprocess, "run", side_effect=subprocess.TimeoutExpired(cmd="ffprobe", timeout=15)
        ):
            result = svc.test_camera_connection("rtsp", RTSP_URL, "TEST_CONN_TOKEN")
        self.assertEqual(result["result"], "timeout")

    def test_missing_credential_ref_is_unreachable_not_a_crash(self):
        result = svc.test_camera_connection("rtsp", RTSP_URL, "DEFINITELY_NOT_SET_XYZ")
        self.assertEqual(result["result"], "unreachable")

    def test_does_not_leak_the_resolved_url_in_the_result(self):
        stderr = f"rtsps://192.0.2.10:7441/abc123?enableSrtp: some error\n"
        with mock.patch.object(svc.subprocess, "run", return_value=_completed(1, stderr=stderr)):
            result = svc.test_camera_connection("rtsp", RTSP_URL, "TEST_CONN_TOKEN")
        self.assertNotIn("abc123", str(result))


class TestFileConnectionTest(unittest.TestCase):
    @_NEEDS_VIDEO
    def test_ok_for_a_real_video_file(self):
        result = svc.test_camera_connection("file", "datasets/videos/Video_DTNTF_2.mp4")
        self.assertEqual(result["result"], "ok")
        self.assertGreater(result["width"], 0)
        self.assertGreater(result["height"], 0)

    def test_unreachable_for_a_missing_file(self):
        result = svc.test_camera_connection("file", "datasets/videos/does_not_exist.mp4")
        self.assertEqual(result["result"], "unreachable")


if __name__ == "__main__":
    unittest.main()
