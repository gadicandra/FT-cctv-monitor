# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Register a camera from a configs/cameras/*.json file, with that file's
calibration as its active calibration -- no re-clicking in the wizard.

The points in the file were clicked by a person and the world sizes were
measured on site (see the file's calibration_method/status); this only
copies them into the database, through the same FR-06/FR-08 validation the
wizard's save uses. frame_width/frame_height are stored too, so a larger
same-aspect source (e.g. the 4K main stream) is scaled down to them.

    python scripts/import_calibration.py configs/cameras/dtntf.json
    python scripts/import_calibration.py configs/cameras/dtntf.json --name DTNTF --speed-limit 30

Re-running for the same camera name adds a new calibration version and
deactivates the old one, exactly like saving again in the wizard.
"""
import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.db.database import SessionLocal  # noqa: E402
from backend.app.db.models import Calibration, Camera  # noqa: E402
from backend.app.services.calibration_service import CalibrationValidationError, validate_and_compute  # noqa: E402

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("config", type=Path)
    parser.add_argument("--name", help="camera name (default: camera_name in the file)")
    parser.add_argument("--speed-limit", type=int, help="km/h (default: speed_limit_kmh in the file)")
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text())
    cal = cfg["calibration"]
    name = args.name or cfg["camera_name"]
    try:
        homography, error_px, zone_m = validate_and_compute(
            cal["image_points"], cal["world_width_m"], cal["world_height_m"], cal["entry_line"], cal["exit_line"]
        )
    except CalibrationValidationError as e:
        sys.exit(f"Calibration in {args.config} rejected: {e}")

    db = SessionLocal()
    try:
        camera = db.query(Camera).filter(Camera.name == name, Camera.is_deleted == False).first()  # noqa: E712
        if camera is None:
            camera = Camera(
                name=name,
                location=cfg.get("location"),
                source_type="file",
                source_url=cfg["source_videos"][0],
                speed_limit_kmh=args.speed_limit or cfg["speed_limit_kmh"],
                direction_a_label=cfg.get("direction_a_label"),
                direction_b_label=cfg.get("direction_b_label"),
            )
            db.add(camera)
            db.flush()
        elif camera.helmet_portal:
            sys.exit(f"'{name}' is a helmet camera; it takes no speed calibration")

        previous = db.query(Calibration).filter(Calibration.camera_id == camera.id, Calibration.is_active == True).first()  # noqa: E712
        if previous:
            previous.is_active = False
        db.add(Calibration(
            camera_id=camera.id,
            version=(previous.version + 1) if previous else 1,
            is_active=True,
            frame_width=cfg["frame_width"],
            frame_height=cfg["frame_height"],
            image_points=cal["image_points"],
            world_width_m=cal["world_width_m"],
            world_height_m=cal["world_height_m"],
            entry_line=cal["entry_line"],
            exit_line=cal["exit_line"],
            homography_matrix=homography,
            zone_distance_m=zone_m,
            reprojection_error_px=error_px,
        ))
        if camera.status in ("unconfigured", "error"):
            camera.status = "calibrated"
        db.commit()
        print(
            f"Camera '{camera.name}' (id {camera.id}): calibration from {args.config.name}, "
            f"frame {cfg['frame_width']}x{cfg['frame_height']}, world {cal['world_width_m']} x {cal['world_height_m']} m, "
            f"zone {zone_m:.2f} m, speed limit {camera.speed_limit_kmh} km/h"
        )
    finally:
        db.close()

if __name__ == "__main__":
    main()
