# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FR-27/FR-29/FR-30 acceptance against the real app and database, without
running the model: violations are inserted directly, the way HelmetWorker
would write them."""
import datetime
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.db.database import SessionLocal
from backend.app.db.models import Camera, HelmetSession, HelmetViolation
from backend.app.main import app
from tests.auth_helpers import create_test_user, delete_test_user, login

class TestHelmetEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.user_id = create_test_user()

    @classmethod
    def tearDownClass(cls):
        delete_test_user(cls.user_id)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db = SessionLocal()
        try:
            cam = Camera(name="_test_helmet_cam", source_type="file", source_url="datasets/videos/x.mp4",
                         helmet_portal="MSK", status="calibrated")
            speed_cam = Camera(name="_test_speed_cam", source_type="file", source_url="datasets/videos/x.mp4",
                               speed_limit_kmh=30)
            db.add_all([cam, speed_cam])
            db.commit()
            session = HelmetSession(camera_id=cam.id, portal="MSK", model_version="helm-v1")
            db.add(session)
            db.commit()
            self.camera_id, self.speed_camera_id = cam.id, speed_cam.id
            self.ids = []
            for i, lane in enumerate(["MSK-G1", "MSK-G2", "MSK-G2"]):
                head = Path(self.tmp.name) / f"head{i}.jpg"
                head.write_bytes(b"\xff\xd8fake")
                v = HelmetViolation(camera_id=cam.id, session_id=session.id, moto_track_id=i, rider_track_id=10 + i,
                                    lane=lane, role="rider", detection_confidence=0.7, vote_ratio=0.8, n_frames=12,
                                    model_version="helm-v1", captured_at=datetime.datetime(2026, 11, 3, 1, i),
                                    head_path=str(head))
                db.add(v)
                db.commit()
                self.ids.append(v.id)
            self.session_id = session.id
        finally:
            db.close()

    def tearDown(self):
        db = SessionLocal()
        try:
            db.query(HelmetViolation).filter(HelmetViolation.session_id == self.session_id).delete()
            db.query(HelmetSession).filter(HelmetSession.id == self.session_id).delete()
            db.query(Camera).filter(Camera.id.in_([self.camera_id, self.speed_camera_id])).delete()
            db.commit()
        finally:
            db.close()
        self.tmp.cleanup()

    def test_requires_login(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/helmet/violations").status_code, 401)
            self.assertEqual(client.get(f"/api/helmet/violations/{self.ids[0]}/evidence/head").status_code, 401)

    def test_list_and_lane_filter(self):
        with TestClient(app) as client:
            login(client)
            body = client.get(f"/api/helmet/violations?camera_id={self.camera_id}").json()
            self.assertEqual(body["total"], 3)
            body = client.get(f"/api/helmet/violations?camera_id={self.camera_id}&lane=MSK-G2").json()
            self.assertEqual(body["total"], 2)

    def test_review_changes_only_review_fields(self):
        with TestClient(app) as client:
            login(client)
            r = client.put(f"/api/helmet/violations/{self.ids[0]}/review", json={"review_status": "confirmed"})
            self.assertEqual(r.status_code, 200)
            item = next(i for i in client.get(f"/api/helmet/violations?camera_id={self.camera_id}").json()["items"]
                        if i["id"] == self.ids[0])
            self.assertEqual(item["review_status"], "confirmed")
            self.assertEqual(item["detection_confidence"], 0.7)
            self.assertEqual(item["model_version"], "helm-v1")
            self.assertEqual(client.put(f"/api/helmet/violations/{self.ids[0]}/review",
                                        json={"review_status": "bogus"}).status_code, 422)

    def test_evidence_served_and_missing_is_404(self):
        with TestClient(app) as client:
            login(client)
            self.assertEqual(client.get(f"/api/helmet/violations/{self.ids[0]}/evidence/head").status_code, 200)
            self.assertEqual(client.get(f"/api/helmet/violations/{self.ids[0]}/evidence/context").status_code, 404)

    def test_filtered_delete_removes_only_matches_and_their_files(self):
        with TestClient(app) as client:
            login(client)
            r = client.delete(f"/api/helmet/violations?camera_id={self.camera_id}&lane=MSK-G1").json()
            self.assertEqual(r, {"deleted_violations": 1, "deleted_evidence_files": 1})
            self.assertEqual(client.get(f"/api/helmet/violations?camera_id={self.camera_id}").json()["total"], 2)
            self.assertEqual(client.delete("/api/helmet/violations?start_time=not-a-date").status_code, 422)
            self.assertEqual(client.get(f"/api/helmet/violations?camera_id={self.camera_id}").json()["total"], 2)

    def test_export_xlsx(self):
        with TestClient(app) as client:
            login(client)
            r = client.get(f"/api/helmet/violations/export.xlsx?camera_id={self.camera_id}")
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.content.startswith(b"PK"))

    def test_start_rejects_a_speed_camera(self):
        with TestClient(app) as client:
            login(client)
            r = client.post("/api/helmet/start", json={"camera_id": self.speed_camera_id})
            self.assertEqual(r.status_code, 409)
            self.assertEqual(r.json()["detail"]["reason"], "not_a_helmet_camera")
            self.assertEqual(client.get("/api/helmet/status").json()["status"], "no_camera")

class TestHelmetCameraFields(unittest.TestCase):
    """FR-27: a helmet camera has no speed limit or direction labels; a
    speed camera still requires a speed limit (FR-01)."""

    @classmethod
    def setUpClass(cls):
        cls.user_id = create_test_user()

    @classmethod
    def tearDownClass(cls):
        delete_test_user(cls.user_id)

    def tearDown(self):
        db = SessionLocal()
        try:
            db.query(Camera).filter(Camera.name.like("_test_fields_%")).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()

    def _post(self, client, **fields):
        body = {"name": "_test_fields_cam", "source_type": "file", "source_url": "datasets/videos/x.mp4", **fields}
        return client.post("/api/cameras", json=body)

    def test_helmet_camera_without_speed_fields_is_accepted(self):
        with TestClient(app) as client:
            login(client)
            r = self._post(client, helmet_portal="KEL")
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIsNone(r.json()["speed_limit_kmh"])

    def test_helmet_camera_with_a_speed_limit_is_rejected(self):
        with TestClient(app) as client:
            login(client)
            self.assertEqual(self._post(client, helmet_portal="KEL", speed_limit_kmh=30).status_code, 422)

    def test_speed_camera_still_requires_a_speed_limit(self):
        with TestClient(app) as client:
            login(client)
            self.assertEqual(self._post(client).status_code, 422)
            self.assertEqual(self._post(client, speed_limit_kmh=30).status_code, 200)

    def test_speed_start_rejects_a_helmet_camera(self):
        with TestClient(app) as client:
            login(client)
            cam_id = self._post(client, helmet_portal="MSK").json()["id"]
            r = client.post("/api/cameras/start", json={"camera_id": cam_id})
            self.assertEqual(r.status_code, 409)
            self.assertEqual(r.json()["detail"]["reason"], "helmet_camera")

if __name__ == "__main__":
    unittest.main()
