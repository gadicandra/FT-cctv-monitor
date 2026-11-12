# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Bridge between the calibration API and vision/'s pure-CV homography math.

backend/app/api/ must never import vision/ directly (FR-23,
tests/test_boundaries.py) -- this module is that bridge, same role
CVWorker._load_calibration() plays for the worker start path.
"""
from vision.calibration.homography import compute_homography, compute_zone_distance, is_convex_quadrilateral
from vision.config import REPROJECTION_ERROR_THRESHOLD_PX

Point = tuple[float, float]


class CalibrationValidationError(Exception):
    """A submitted calibration failed an FR-06/FR-08 acceptance check."""


def validate_and_compute(
    image_points: list[Point],
    world_width_m: float,
    world_height_m: float,
    entry_line: list[Point],
    exit_line: list[Point],
) -> tuple[list[list[float]], float, float]:
    """Validate calibration input and compute its derived geometry.

    Returns (homography_matrix as a plain nested list, the worst-case
    reprojection error in px, the zone distance in metres). Raises
    CalibrationValidationError on any FR-06/FR-08 acceptance failure.

    NOTE: FR-06 also describes a "diagonal sanity check" (transform the
    quad's diagonal and confirm it's within 10% of
    sqrt(width^2+height^2)). That check is intentionally not implemented:
    compute_homography() uses cv2.getPerspectiveTransform, which maps
    image_points onto the (0,0)-(W,0)-(W,H)-(0,H) rectangle EXACTLY by
    construction. That rectangle's diagonal is always sqrt(W^2+H^2) to
    floating-point precision, regardless of whether the real-world quad
    actually has those dimensions -- the check could never fail and adds
    no signal beyond the reprojection-error check below.
    """
    if len(image_points) != 4:
        raise CalibrationValidationError("image_points must contain exactly 4 points")
    if len(entry_line) != 2 or len(exit_line) != 2:
        raise CalibrationValidationError("entry_line and exit_line must each contain exactly 2 points")
    if world_width_m <= 0 or world_height_m <= 0:
        raise CalibrationValidationError("world_width_m and world_height_m must be > 0")
    if not is_convex_quadrilateral(image_points):
        raise CalibrationValidationError(
            "image_points must form a convex quadrilateral -- a self-intersecting or degenerate selection was rejected"
        )

    homography, reprojection_errors_px = compute_homography(image_points, world_width_m, world_height_m)
    max_reprojection_error_px = max(reprojection_errors_px)
    if max_reprojection_error_px >= REPROJECTION_ERROR_THRESHOLD_PX:
        raise CalibrationValidationError(
            f"Reprojection error {max_reprojection_error_px:.4f}px >= "
            f"{REPROJECTION_ERROR_THRESHOLD_PX}px threshold -- the 4 points are likely "
            "close to collinear or otherwise degenerate"
        )

    zone_distance_m = compute_zone_distance(entry_line, exit_line, homography)
    return homography.tolist(), max_reprojection_error_px, zone_distance_m
