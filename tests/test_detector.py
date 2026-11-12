# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for vision.detection.detector module."""
import unittest
from vision.detection.detector import Detection


class TestDetector(unittest.TestCase):
    def test_detection_dataclass(self) -> None:
        """Verify Detection dataclass fields and representation."""
        det = Detection(
            class_id=2,
            class_name="car",
            confidence=0.92,
            box=(10, 20, 100, 200),
        )
        self.assertEqual(det.class_id, 2)
        self.assertEqual(det.class_name, "car")
        self.assertAlmostEqual(det.confidence, 0.92)
        self.assertEqual(det.box, (10, 20, 100, 200))


if __name__ == "__main__":
    unittest.main()
