# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FR-34 endpoint rules against the real app, without DISKA or the model."""
import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.app.db.database import SessionLocal
from backend.app.db.models import Camera
from backend.app.main import app
from tests.auth_helpers import create_test_user, delete_test_user, login

ENV = {
    "DISKA_BASE_URL": "https://diska.example/remote.php/dav/files/adi", "DISKA_USER": "adi",
    "DISKA_APP_PASSWORD": "not-a-real-password", "DISKA_INPUT_DIR": "In", "DISKA_OUTPUT_DIR": "Out",
}

class TestDiskaEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.user_id = create_test_user()

    @classmethod
    def tearDownClass(cls):
        delete_test_user(cls.user_id)

    def setUp(self):
        db = SessionLocal()
        try:
            helmet = Camera(name="_test_diska_helmet", source_type="file", source_url="datasets/videos/x.mp4",
                            helmet_portal="MSK")
            speed = Camera(name="_test_diska_speed", source_type="file", source_url="datasets/videos/x.mp4",
                           speed_limit_kmh=30)
            db.add_all([helmet, speed])
            db.commit()
            self.helmet_id, self.speed_id = helmet.id, speed.id
        finally:
            db.close()

    def tearDown(self):
        db = SessionLocal()
        try:
            db.query(Camera).filter(Camera.id.in_([self.helmet_id, self.speed_id])).delete()
            db.commit()
        finally:
            db.close()

    def test_requires_login(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/diska/status").status_code, 401)
            self.assertEqual(client.post("/api/diska/start", json={"camera_id": 1}).status_code, 401)

    def test_config_never_returns_credentials(self):
        with mock.patch.dict(os.environ, ENV), TestClient(app) as client:
            login(client)
            body = client.get("/api/diska/config").json()
        self.assertEqual(body, {"configured": True, "input_dir": "In", "output_dir": "Out"})
        self.assertNotIn("not-a-real-password", str(body))

    def test_unconfigured_start_is_422(self):
        env = {k: "" for k in ENV}
        with mock.patch.dict(os.environ, env), TestClient(app) as client:
            login(client)
            resp = client.post("/api/diska/start", json={"camera_id": self.speed_id})
        self.assertEqual(resp.status_code, 422)

    def test_helmet_camera_is_rejected(self):
        with mock.patch.dict(os.environ, ENV), TestClient(app) as client:
            login(client)
            resp = client.post("/api/diska/start", json={"camera_id": self.helmet_id})
        self.assertEqual(resp.status_code, 409)

if __name__ == "__main__":
    unittest.main()
