"""Unit tests for vision.config module."""
import unittest

from vision.config import (
    DEFAULT_CONFIDENCE_THRESHOLD,
    DEFAULT_INFERENCE_SIZE,
    VEHICLE_CLASS_IDS,
)


class TestVisionConfig(unittest.TestCase):
    def test_vehicle_class_ids(self) -> None:
        """Verify standard COCO vehicle class IDs (FR-09)."""
        expected = {
            2: "car",
            3: "motorcycle",
            5: "bus",
            7: "truck",
        }
        self.assertEqual(VEHICLE_CLASS_IDS, expected)

    def test_default_thresholds(self) -> None:
        """Verify default confidence threshold and inference size."""
        self.assertIsInstance(DEFAULT_CONFIDENCE_THRESHOLD, float)
        self.assertTrue(0.0 < DEFAULT_CONFIDENCE_THRESHOLD < 1.0)
        self.assertEqual(DEFAULT_INFERENCE_SIZE, 640)


if __name__ == "__main__":
    unittest.main()
