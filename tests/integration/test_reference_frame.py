# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FR-05 reference-frame capture: POST/GET /api/cameras/{id}/calibrations/reference-frame.

Runs against the real FastAPI app and a real video file, like
test_lifecycle.py -- frame capture goes through OpenCV, not a mock.
"""
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.frame_capture_service import get_reference_frame_path
from tests.auth_helpers import create_test_user, delete_test_user, login

SOURCE_URL = "datasets/videos/Video_DTNTF_2.mp4"


_VIDEO = Path(__file__).resolve().parents[2] / "datasets/videos/Video_DTNTF_2.mp4"
_NEEDS_VIDEO = unittest.skipUnless(_VIDEO.exists(), "test footage datasets/videos/Video_DTNTF_2.mp4 is not in the repository (videos are never committed)")


class TestReferenceFrameCapture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.user_id = create_test_user()

    @classmethod
    def tearDownClass(cls):
        delete_test_user(cls.user_id)

    def setUp(self):
        with TestClient(app) as client:
            login(client)
            cam_resp = client.post("/api/cameras", json={
                "name": "Test Reference Frame Camera",
                "source_type": "file",
                "source_url": SOURCE_URL,
                "speed_limit_kmh": 30,
                "direction_a_label": "masuk",
                "direction_b_label": "keluar",
            })
            self.assertEqual(cam_resp.status_code, 200, cam_resp.text)
            self.camera_id = cam_resp.json()["id"]

    def tearDown(self):
        with TestClient(app) as client:
            login(client)
            client.delete(f"/api/cameras/{self.camera_id}")
        get_reference_frame_path(self.camera_id).unlink(missing_ok=True)

    def test_get_before_capture_is_404(self):
        with TestClient(app) as client:
            login(client)
            resp = client.get(f"/api/cameras/{self.camera_id}/calibrations/reference-frame")
        self.assertEqual(resp.status_code, 404)

    @_NEEDS_VIDEO
    def test_capture_then_redisplay(self):
        with TestClient(app) as client:
            login(client)
            capture_resp = client.post(f"/api/cameras/{self.camera_id}/calibrations/reference-frame")
            self.assertEqual(capture_resp.status_code, 200, capture_resp.text)
            body = capture_resp.json()
            self.assertGreater(body["frame_width"], 0)
            self.assertGreater(body["frame_height"], 0)
            self.assertEqual(
                body["reference_frame_url"],
                f"/api/cameras/{self.camera_id}/calibrations/reference-frame",
            )

            get_resp = client.get(f"/api/cameras/{self.camera_id}/calibrations/reference-frame")
            self.assertEqual(get_resp.status_code, 200)
            self.assertEqual(get_resp.headers["content-type"], "image/jpeg")
            self.assertGreater(len(get_resp.content), 0)

    def test_capture_from_an_unreachable_rtsp_source_fails_cleanly(self):
        with TestClient(app) as client:
            login(client)
            rtsp_cam_resp = client.post("/api/cameras", json={
                "name": "Test Reference Frame RTSP Camera",
                "source_type": "rtsp",
                "source_url": "rtsp://example.invalid/stream",
                "speed_limit_kmh": 30,
                "direction_a_label": "masuk",
                "direction_b_label": "keluar",
            })
            self.assertEqual(rtsp_cam_resp.status_code, 200, rtsp_cam_resp.text)
            rtsp_camera_id = rtsp_cam_resp.json()["id"]

            try:
                resp = client.post(f"/api/cameras/{rtsp_camera_id}/calibrations/reference-frame")
                self.assertEqual(resp.status_code, 422)
            finally:
                client.delete(f"/api/cameras/{rtsp_camera_id}")

    @_NEEDS_VIDEO
    def test_calibration_created_after_capture_links_reference_frame(self):
        with TestClient(app) as client:
            login(client)
            capture_resp = client.post(f"/api/cameras/{self.camera_id}/calibrations/reference-frame")
            self.assertEqual(capture_resp.status_code, 200, capture_resp.text)

            calib_resp = client.post(f"/api/cameras/{self.camera_id}/calibrations", json={
                "image_points": [[100, 500], [1300, 500], [1300, 700], [100, 700]],
                "world_width_m": 6.0,
                "world_height_m": 20.0,
                "entry_line": [[100, 500], [1300, 500]],
                "exit_line": [[100, 700], [1300, 700]],
            })
            self.assertEqual(calib_resp.status_code, 200, calib_resp.text)
            self.assertIsNotNone(calib_resp.json()["reference_frame_path"])


if __name__ == "__main__":
    unittest.main()
