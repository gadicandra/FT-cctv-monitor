# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""FR-22 regression test: starting an uncalibrated camera must return 409.

This was an M1.1 known issue (CalibrationError swallowed into worker
status instead of raised) fixed during M1.2, but never had a dedicated
test -- CLAUDE.md's "Known issues" section kept listing it as open long
after the fix landed. This test is what actually closes it out.
"""
import unittest

from fastapi.testclient import TestClient

from backend.app.main import app
from tests.auth_helpers import create_test_user, delete_test_user, login


class TestStartUncalibratedCamera(unittest.TestCase):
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
                "name": "Test Uncalibrated Start Camera",
                "source_type": "file",
                "source_url": "datasets/videos/Video_DTNTF_2.mp4",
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

    def test_start_without_calibration_returns_409(self):
        with TestClient(app) as client:
            login(client)
            resp = client.post("/api/cameras/start", json={"camera_id": self.camera_id})

        self.assertEqual(resp.status_code, 409, resp.text)
        self.assertEqual(resp.json()["detail"]["reason"], "calibration_required")


if __name__ == "__main__":
    unittest.main()
