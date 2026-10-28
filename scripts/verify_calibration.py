# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Verify a camera calibration config: FR-06 homography reprojection error
and FR-08 measurement-zone distance. Run this before a calibration is trusted
for speed estimation -- it does not modify or save anything.
"""
import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.calibration.homography import compute_homography, compute_zone_distance  # noqa: E402
from vision.config import REPROJECTION_ERROR_THRESHOLD_PX  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, help="Path to a camera config JSON (e.g. configs/cameras/dtntf.json)")
    args = parser.parse_args()

    config = json.loads(args.config.read_text())
    calibration = config["calibration"]
    image_points = calibration["image_points"]
    world_width_m = calibration["world_width_m"]
    world_height_m = calibration["world_height_m"]

    print(f"Camera: {config['camera_name']}")
    print(f"Frame: {config['frame_width']}x{config['frame_height']} @ {config['video_fps']} fps")
    print(f"World dimensions: {world_width_m}m (width) x {world_height_m}m (height)")

    homography, reprojection_errors_px = compute_homography(image_points, world_width_m, world_height_m)

    print(f"\nReprojection error per point (FR-06: must be < {REPROJECTION_ERROR_THRESHOLD_PX}px):")
    rejected = False
    for i, (point, error) in enumerate(zip(image_points, reprojection_errors_px), start=1):
        ok = error < REPROJECTION_ERROR_THRESHOLD_PX
        rejected = rejected or not ok
        print(f"  P{i} {tuple(point)}: {error:.6f}px [{'OK' if ok else 'FAIL'}]")

    if rejected:
        print(f"\nCalibration REJECTED: reprojection error exceeds {REPROJECTION_ERROR_THRESHOLD_PX}px (FR-06).")
        return

    zone_distance_m = compute_zone_distance(calibration["entry_line"], calibration["exit_line"], homography)
    print(f"\nComputed zone distance (FR-08): {zone_distance_m:.4f}m")
    print(f"Configured world_height_m:      {world_height_m:.4f}m")
    print(f"Difference:                     {abs(zone_distance_m - world_height_m):.4f}m")


if __name__ == "__main__":
    main()
