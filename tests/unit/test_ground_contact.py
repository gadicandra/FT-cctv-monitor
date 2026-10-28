# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for the ground-contact point calculation (FR-11, M0.3 hard-gate
definition of done -- PRD Section 20)."""
import unittest

from vision.tracking.tracker import ground_contact_point


class TestGroundContactPoint(unittest.TestCase):
    def test_bottom_centre_not_centroid(self) -> None:
        """FR-11: the reference point is (x_center, y_bottom), not the box
        centroid. For box (100, 200, 300, 400), the centroid would be
        (200, 300); the correct ground-contact point is (200, 400)."""
        self.assertEqual(ground_contact_point((100, 200, 300, 400)), (200, 400))

    def test_box_at_top_left_corner(self) -> None:
        """Edge case: box touching the frame's top-left corner."""
        self.assertEqual(ground_contact_point((0, 0, 100, 50)), (50, 50))

    def test_box_at_frame_boundary(self) -> None:
        """Edge case: box touching the bottom-right corner of a 1920x1080 frame."""
        self.assertEqual(ground_contact_point((1800, 900, 1920, 1080)), (1860, 1080))

    def test_never_returns_centroid(self) -> None:
        """For any box with positive height, the ground-contact y must sit
        below the centroid y -- the whole point of FR-11 is that this
        function must never degrade into a centroid calculation."""
        boxes = [
            (100, 200, 300, 400),
            (0, 0, 100, 50),
            (1800, 900, 1920, 1080),
            (50, 10, 60, 1000),
            (0, 0, 1, 2),
        ]
        for box in boxes:
            with self.subTest(box=box):
                _, _, _, y2 = box
                y1 = box[1]
                centroid_y = (y1 + y2) / 2
                _, ground_contact_y = ground_contact_point(box)
                self.assertGreater(ground_contact_y, centroid_y)


if __name__ == "__main__":
    unittest.main()
