# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Timestamps on speed records: stored as naive UTC, served with a "Z" so a
browser can show them in the viewer's local time, and filters accept either
a bare or an offset-qualified value."""
import datetime
import unittest

from fastapi import HTTPException

from backend.app.api.records import _parse_time_param, _utc_iso


class TestUtcIso(unittest.TestCase):
    def test_serialises_with_explicit_z(self):
        self.assertEqual(_utc_iso(datetime.datetime(2026, 10, 7, 8, 56, 27)), "2026-10-07T08:56:27Z")

    def test_none_stays_none(self):
        self.assertIsNone(_utc_iso(None))


class TestParseTimeParam(unittest.TestCase):
    def test_z_suffix_becomes_naive_utc(self):
        self.assertEqual(_parse_time_param("t", "2026-10-07T08:56:27.000Z"), datetime.datetime(2026, 10, 7, 8, 56, 27))

    def test_offset_is_converted_to_utc(self):
        self.assertEqual(_parse_time_param("t", "2026-10-07T15:56:27+07:00"), datetime.datetime(2026, 10, 7, 8, 56, 27))

    def test_bare_value_is_taken_as_utc(self):
        self.assertEqual(_parse_time_param("t", "2026-10-07T08:56:27"), datetime.datetime(2026, 10, 7, 8, 56, 27))

    def test_garbage_is_rejected(self):
        with self.assertRaises(HTTPException) as ctx:
            _parse_time_param("start_time", "yesterday")
        self.assertEqual(ctx.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
