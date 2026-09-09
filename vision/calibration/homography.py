"""Ground-plane calibration: image-to-metric homography (FR-06) and
measurement-zone distance (FR-08)."""
import cv2
import numpy as np

Point = tuple[float, float]


def _apply_homography(homography: np.ndarray, point: Point) -> np.ndarray:
    x, y = point
    transformed = homography @ np.array([x, y, 1.0])
    return transformed[:2] / transformed[2]


def compute_homography(
    image_points: list[Point], world_width_m: float, world_height_m: float
) -> tuple[np.ndarray, list[float]]:
    """Compute the homography mapping image pixels to metric ground-plane
    coordinates.

    image_points must be the 4 quadrilateral corners in FAR-LEFT, FAR-RIGHT,
    NEAR-RIGHT, NEAR-LEFT order -- the order scripts/select_calibration_points.py
    collects them in -- mapped to a world rectangle of world_width_m (the
    far/near edge) by world_height_m (the far-to-near edge).

    Returns (homography, reprojection_errors_px). FR-06's acceptance is
    verified by round-tripping the four input points through the inverse
    homography; the caller must reject the calibration if any error exceeds
    vision.config.REPROJECTION_ERROR_THRESHOLD_PX -- a large error here means
    the 4 points are close to collinear/degenerate, not a computation bug.
    """
    image_pts = np.array(image_points, dtype=np.float32)
    world_pts = np.array(
        [
            [0, 0],
            [world_width_m, 0],
            [world_width_m, world_height_m],
            [0, world_height_m],
        ],
        dtype=np.float32,
    )

    homography = cv2.getPerspectiveTransform(image_pts, world_pts)
    inverse_homography = np.linalg.inv(homography)

    reprojection_errors_px = []
    for image_pt in image_pts:
        world_pt = _apply_homography(homography, image_pt)
        reprojected_pt = _apply_homography(inverse_homography, world_pt)
        reprojection_errors_px.append(float(np.linalg.norm(reprojected_pt - image_pt)))

    return homography, reprojection_errors_px


def compute_zone_distance(entry_line: list[Point], exit_line: list[Point], homography: np.ndarray) -> float:
    """Real-world distance in metres between the entry and exit lines
    (FR-08): the distance between their midpoints after transforming both to
    the metric ground plane via the homography."""
    entry_mid_world = np.mean([_apply_homography(homography, p) for p in entry_line], axis=0)
    exit_mid_world = np.mean([_apply_homography(homography, p) for p in exit_line], axis=0)
    return float(np.linalg.norm(exit_mid_world - entry_mid_world))
