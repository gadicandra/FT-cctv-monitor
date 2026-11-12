# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for vision.config module."""
import unittest

from vision.config import (
    CLASS_CONFIDENCE_THRESHOLDS,
    DEFAULT_INFERENCE_SIZE,
    VEHICLE_CLASS_IDS,
    YOLO_RAW_CONFIDENCE,
)


class TestVisionConfig(unittest.TestCase):
    def test_vehicle_class_ids(self) -> None:
        """Verify enabled vehicle class IDs (FR-09, scope reduced to car/motorcycle
        after a confidence-distribution review)."""
        expected = {
            2: "car",
            3: "motorcycle",
        }
        self.assertEqual(VEHICLE_CLASS_IDS, expected)

    def test_default_thresholds(self) -> None:
        """Verify per-class confidence thresholds and inference size."""
        self.assertEqual(set(CLASS_CONFIDENCE_THRESHOLDS.keys()), set(VEHICLE_CLASS_IDS.keys()))
        for threshold in CLASS_CONFIDENCE_THRESHOLDS.values():
            self.assertTrue(0.0 < threshold < 1.0)
        self.assertTrue(0.0 < YOLO_RAW_CONFIDENCE < min(CLASS_CONFIDENCE_THRESHOLDS.values()))
        self.assertEqual(DEFAULT_INFERENCE_SIZE, 640)


if __name__ == "__main__":
    unittest.main()
