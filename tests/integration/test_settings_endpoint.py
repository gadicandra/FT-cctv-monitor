# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FR-17: retention settings are readable and editable through the API."""
import unittest

from fastapi.testclient import TestClient

from backend.app.db.database import SessionLocal
from backend.app.db.models import RetentionSettings
from backend.app.main import app
from backend.app.services import retention_service
from backend.app.services.snapshot_service import (
    DEFAULT_SNAPSHOT_RETENTION_DAYS,
    DEFAULT_SPEED_RECORD_RETENTION_DAYS,
)
from tests.auth_helpers import create_test_user, delete_test_user, login


class TestSettingsEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.user_id = create_test_user()

    @classmethod
    def tearDownClass(cls):
        delete_test_user(cls.user_id)

    def setUp(self):
        self.db = SessionLocal()
        self.db.query(RetentionSettings).filter(
            RetentionSettings.id == retention_service.SETTINGS_ROW_ID
        ).delete()
        self.db.commit()

    def tearDown(self):
        self.db.query(RetentionSettings).filter(
            RetentionSettings.id == retention_service.SETTINGS_ROW_ID
        ).delete()
        self.db.commit()
        self.db.close()

    def test_get_settings_returns_defaults_before_any_update(self):
        with TestClient(app) as client:
            login(client)
            resp = client.get("/api/settings")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {
            "snapshot_retention_days": DEFAULT_SNAPSHOT_RETENTION_DAYS,
            "speed_record_retention_days": DEFAULT_SPEED_RECORD_RETENTION_DAYS,
        })

    def test_put_settings_updates_and_persists(self):
        with TestClient(app) as client:
            login(client)
            put_resp = client.put("/api/settings", json={
                "snapshot_retention_days": 14,
                "speed_record_retention_days": 200,
            })
            self.assertEqual(put_resp.status_code, 200, put_resp.text)
            self.assertEqual(put_resp.json(), {
                "snapshot_retention_days": 14,
                "speed_record_retention_days": 200,
            })

            get_resp = client.get("/api/settings")
            self.assertEqual(get_resp.json(), {
                "snapshot_retention_days": 14,
                "speed_record_retention_days": 200,
            })

    def test_put_settings_rejects_non_positive_values(self):
        with TestClient(app) as client:
            login(client)
            resp = client.put("/api/settings", json={
                "snapshot_retention_days": 0,
                "speed_record_retention_days": 365,
            })
        self.assertEqual(resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
