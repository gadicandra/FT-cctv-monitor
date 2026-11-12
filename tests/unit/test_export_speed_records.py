# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Spreadsheet export of speed records, against a throwaway in-memory
SQLite database (never the shared dev database)."""
import datetime
import io
import unittest
import zipfile
import xml.etree.ElementTree as ET

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.api.records import export_speed_records_xlsx
from backend.app.db.database import Base
from backend.app.db.models import Calibration, Camera, ProcessingSession, SpeedRecord
from backend.app.services.xlsx_export import build_xlsx

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def read_rows(xlsx_bytes: bytes) -> list[list[str]]:
    """Parses the first sheet back into rows of cell text."""
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
        root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
    rows = []
    for row in root.iterfind(".//m:row", NS):
        cells = []
        for c in row.iterfind("m:c", NS):
            if c.get("t") == "inlineStr":
                cells.append("".join(t.text or "" for t in c.iterfind(".//m:t", NS)))
            else:
                cells.append(c.find("m:v", NS).text)
        rows.append(cells)
    return rows


class TestBuildXlsx(unittest.TestCase):
    def test_round_trips_text_numbers_and_escapes_xml(self):
        data = build_xlsx("S", ["A", "B"], [["x & <y>", 3.5], ["", 7]], [10, 10])
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            self.assertIsNone(zf.testzip())
            for name in zf.namelist():
                ET.fromstring(zf.read(name))  # every part is well-formed XML
        self.assertEqual(read_rows(data), [["A", "B"], ["x & <y>", "3.5"], ["", "7"]])


class TestExportSpeedRecords(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        camera = Camera(name="Cam A", source_type="file", source_url="x.mp4", speed_limit_kmh=30,
                        direction_a_label="a", direction_b_label="b")
        self.db.add(camera)
        self.db.commit()
        cal = Calibration(camera_id=camera.id, version=1, is_active=True)
        self.db.add(cal)
        self.db.commit()
        sess = ProcessingSession(camera_id=camera.id, calibration_id=cal.id)
        self.db.add(sess)
        self.db.commit()
        self.camera_id, self.cal_id, self.sess_id = camera.id, cal.id, sess.id

    def tearDown(self):
        self.db.close()

    def _add(self, speed, overspeed, cls="car", exit_ts=datetime.datetime(2026, 11, 2, 17, 30, 5)):
        self.db.add(SpeedRecord(
            camera_id=self.camera_id, session_id=self.sess_id, calibration_id=self.cal_id, track_id=1,
            vehicle_class=cls, speed_kmh=speed, direction="a", elapsed_seconds=1.0, zone_distance_m=14.0,
            applied_speed_limit_kmh=30, is_overspeed=overspeed, exit_timestamp=exit_ts))
        self.db.commit()

    def test_columns_and_local_time_conversion(self):
        self._add(42.345, True, cls="motorcycle")
        # Browser UTC+7 reports getTimezoneOffset() == -420.
        resp = export_speed_records_xlsx(tz_offset_minutes=-420, db=self.db)
        rows = read_rows(resp.body)
        self.assertEqual(rows[0], ["ID", "CAMERA", "DATE", "TIME", "CLASS", "SPEED", "STATUS"])
        self.assertEqual(rows[1][1:], ["Cam A", "2026-11-03", "00:30:05", "Motorcycle", "42.34", "Overspeed"])
        self.assertIn(".xlsx", resp.headers["content-disposition"])

    def test_filters_apply_and_empty_match_is_404(self):
        self._add(20.0, False)
        self._add(50.0, True)
        rows = read_rows(export_speed_records_xlsx(overspeed_only=True, db=self.db).body)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][-1], "Overspeed")
        with self.assertRaises(HTTPException) as ctx:
            export_speed_records_xlsx(speed_min=999, db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_rejects_absurd_timezone_offset(self):
        with self.assertRaises(HTTPException) as ctx:
            export_speed_records_xlsx(tz_offset_minutes=5000, db=self.db)
        self.assertEqual(ctx.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
