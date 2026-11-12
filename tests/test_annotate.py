# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for vision.video.annotate module."""
import unittest
import numpy as np

from vision.detection.detector import Detection
from vision.video.annotate import annotate_frame, draw_fps_overlay


class TestAnnotate(unittest.TestCase):
    def setUp(self) -> None:
        """Create a blank synthetic frame (640x480 RGB)."""
        self.frame = np.zeros((480, 640, 3), dtype=np.uint8)

    def test_annotate_frame_returns_copy_with_same_shape(self) -> None:
        """Verify annotate_frame returns a new array of matching shape."""
        detections = [
            Detection(class_id=2, class_name="car", confidence=0.85, box=(50, 50, 200, 200)),
            Detection(class_id=3, class_name="motorcycle", confidence=0.75, box=(300, 100, 400, 250)),
        ]
        annotated = annotate_frame(self.frame, detections)
        self.assertEqual(annotated.shape, self.frame.shape)
        # Verify original frame was not mutated
        self.assertEqual(np.count_nonzero(self.frame), 0)
        # Verify annotated frame contains drawn pixels
        self.assertGreater(np.count_nonzero(annotated), 0)

    def test_draw_fps_overlay(self) -> None:
        """Verify draw_fps_overlay draws FPS text without errors."""
        annotated = annotate_frame(self.frame, [])
        result = draw_fps_overlay(annotated, video_fps=25.0, processing_fps=31.5)
        self.assertEqual(result.shape, self.frame.shape)
        self.assertGreater(np.count_nonzero(result), 0)


if __name__ == "__main__":
    unittest.main()
