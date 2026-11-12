# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for FR-06/FR-08 calibration validation (vision homography
geometry checks, and the API-facing service that wires them together)."""
import unittest

from backend.app.services.calibration_service import CalibrationValidationError, validate_and_compute
from vision.calibration.homography import is_convex_quadrilateral

# A real, previously-computed calibration (configs/cameras/dtntf.json) --
# used to confirm the checks accept a genuine, non-degenerate quadrilateral.
DTNTF_IMAGE_POINTS = [(415, 288), (575, 239), (1263, 431), (684, 755)]
DTNTF_WORLD_WIDTH_M = 6.0
DTNTF_WORLD_HEIGHT_M = 12.7105
DTNTF_ENTRY_LINE = [(453, 357), (690, 271)]
DTNTF_EXIT_LINE = [(1259, 428), (683, 752)]


class TestIsConvexQuadrilateral(unittest.TestCase):
    def test_real_calibration_quad_is_convex(self) -> None:
        self.assertTrue(is_convex_quadrilateral(DTNTF_IMAGE_POINTS))

    def test_self_intersecting_bowtie_is_rejected(self) -> None:
        # Swapping two adjacent corners turns a square into a bowtie.
        bowtie = [(0, 0), (100, 100), (100, 0), (0, 100)]
        self.assertFalse(is_convex_quadrilateral(bowtie))

    def test_three_collinear_points_is_rejected(self) -> None:
        degenerate = [(0, 0), (50, 0), (100, 0), (0, 100)]
        self.assertFalse(is_convex_quadrilateral(degenerate))

    def test_wrong_point_count_is_rejected(self) -> None:
        self.assertFalse(is_convex_quadrilateral([(0, 0), (1, 0), (1, 1)]))


class TestValidateAndCompute(unittest.TestCase):
    def test_real_calibration_is_accepted_and_computes_zone_distance(self) -> None:
        homography_matrix, max_reprojection_error_px, zone_distance_m = validate_and_compute(
            DTNTF_IMAGE_POINTS, DTNTF_WORLD_WIDTH_M, DTNTF_WORLD_HEIGHT_M, DTNTF_ENTRY_LINE, DTNTF_EXIT_LINE
        )
        self.assertEqual(len(homography_matrix), 3)
        self.assertLess(max_reprojection_error_px, 2.0)
        self.assertGreater(zone_distance_m, 0)

    def test_wrong_image_point_count_is_rejected(self) -> None:
        with self.assertRaises(CalibrationValidationError):
            validate_and_compute(
                DTNTF_IMAGE_POINTS[:3], DTNTF_WORLD_WIDTH_M, DTNTF_WORLD_HEIGHT_M, DTNTF_ENTRY_LINE, DTNTF_EXIT_LINE
            )

    def test_wrong_line_point_count_is_rejected(self) -> None:
        with self.assertRaises(CalibrationValidationError):
            validate_and_compute(
                DTNTF_IMAGE_POINTS, DTNTF_WORLD_WIDTH_M, DTNTF_WORLD_HEIGHT_M, [(0, 0)], DTNTF_EXIT_LINE
            )

    def test_non_positive_world_dimensions_are_rejected(self) -> None:
        with self.assertRaises(CalibrationValidationError):
            validate_and_compute(DTNTF_IMAGE_POINTS, 0, DTNTF_WORLD_HEIGHT_M, DTNTF_ENTRY_LINE, DTNTF_EXIT_LINE)
        with self.assertRaises(CalibrationValidationError):
            validate_and_compute(DTNTF_IMAGE_POINTS, DTNTF_WORLD_WIDTH_M, -1, DTNTF_ENTRY_LINE, DTNTF_EXIT_LINE)

    def test_non_convex_quad_is_rejected(self) -> None:
        bowtie = [(0, 0), (100, 100), (100, 0), (0, 100)]
        with self.assertRaises(CalibrationValidationError):
            validate_and_compute(bowtie, DTNTF_WORLD_WIDTH_M, DTNTF_WORLD_HEIGHT_M, DTNTF_ENTRY_LINE, DTNTF_EXIT_LINE)


if __name__ == "__main__":
    unittest.main()
