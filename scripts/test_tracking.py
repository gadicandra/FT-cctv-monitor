# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Verify tracking on a short segment before running it over a full video.

M0.3 scope: a fixed-length segment test only. No full-video loop (that is
run_offline.py's job once tracking is verified), no speed estimation.
"""
import argparse
import sys
from collections import deque
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.config import DEFAULT_INFERENCE_SIZE, TRACKING_TRAIL_LENGTH  # noqa: E402
from vision.tracking.tracker import VehicleTracker  # noqa: E402
from vision.video.annotate import annotate_tracking_frame  # noqa: E402
from vision.video.capture import VideoFileCapture  # noqa: E402

DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "yolo11n.pt"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "outputs" / "tracking_test"

# ~3s at 30fps -- long enough to see IDs persist (or switch) across several
# seconds of motion, short enough to review by eye frame by frame.
SEGMENT_LENGTH = 90


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Path to the video file")
    parser.add_argument("--start-frame", type=int, default=0, help="First frame index of the segment")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Path to YOLO weights")
    parser.add_argument("--imgsz", type=int, default=DEFAULT_INFERENCE_SIZE, help="Inference image size")
    parser.add_argument(
        "--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Directory to save annotated JPEGs to"
    )
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    tracker = VehicleTracker(args.model, args.imgsz)

    ids_by_frame: dict[int, list[int]] = {}
    trails: dict[int, deque[tuple[int, int]]] = {}

    with VideoFileCapture(args.video) as capture:
        if not (0 <= args.start_frame < capture.frame_count):
            raise SystemExit(
                f"--start-frame {args.start_frame} out of range (frame_count={capture.frame_count})"
            )

        end_frame = args.start_frame + SEGMENT_LENGTH
        for frame_index, frame in enumerate(capture.frames()):
            if frame_index < args.start_frame:
                continue
            if frame_index >= end_frame:
                break

            tracked_vehicles = tracker.track(frame)

            for vehicle in tracked_vehicles:
                trail = trails.setdefault(vehicle.track_id, deque(maxlen=TRACKING_TRAIL_LENGTH))
                trail.append(vehicle.ground_contact_point)

            annotated = annotate_tracking_frame(frame, tracked_vehicles, trails)

            output_path = args.output_dir / f"frame{frame_index:05d}.jpg"
            cv2.imwrite(str(output_path), annotated)

            track_ids = sorted(v.track_id for v in tracked_vehicles)
            ids_by_frame[frame_index] = track_ids
            print(f"frame {frame_index:05d}: track IDs = {track_ids}")

    all_ids = sorted({track_id for ids in ids_by_frame.values() for track_id in ids})
    print()
    print("=" * 50)
    print("SUMMARY")
    print("=" * 50)
    print(f"video:             {args.video.name}")
    print(f"segment:           frames {args.start_frame} to {end_frame - 1}")
    print(f"frames processed:  {len(ids_by_frame)}")
    print(f"unique track IDs:  {len(all_ids)} -> {all_ids}")
    print(f"saved to:          {args.output_dir}")


if __name__ == "__main__":
    main()
