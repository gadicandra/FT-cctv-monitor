# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Interactive frame-by-frame manual ground-truth tool (M0.5, PRD Section 17.1
stopwatch-fallback ground truth).

Shows the RAW video only -- no detection or tracking overlay -- so a human's
judgement of when a vehicle crosses the entry/exit line is never biased by
what the pipeline itself thinks. The operator marks each vehicle's own
entry/exit crossing frame by eye; this script converts that into
manual_speed_kmh using the same zone_distance_m math run_speed.py uses
(vision/calibration/homography.py) and this video file's own FPS (FR-13:
read from the file, never hardcoded), so the manual number is directly
comparable to the pipeline's.

Controls:
  d  forward 1 frame          a  back 1 frame
  w  forward 5 frames         s  back 5 frames
  j  jump to a frame number (typed at the terminal)
  1  mark ENTRY frame for the current vehicle
  2  mark EXIT frame for the current vehicle
  c  toggle current vehicle's class (car / motorcycle)
  n  finalize current vehicle (needs both entry and exit marked) and start a new one
  q  finalize current vehicle if complete, write the CSV, and quit
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.calibration.homography import compute_homography, compute_zone_distance  # noqa: E402

DEFAULT_CONFIG_PATH = REPO_ROOT / "configs" / "cameras" / "dtntf.json"
DEFAULT_OUTPUT_CSV_DIR = REPO_ROOT / "outputs" / "ground_truth"

# Same entry/exit color convention as vision/video/annotate.py, so this
# tool's lines and the pipeline's annotated output read as the same zone.
ENTRY_LINE_COLOR = (255, 0, 0)   # blue (BGR)
EXIT_LINE_COLOR = (0, 0, 255)    # red (BGR)
LINE_THICKNESS = 2

FRAME_NUMBER_FONT = cv2.FONT_HERSHEY_SIMPLEX
FRAME_NUMBER_SCALE = 2.0
FRAME_NUMBER_THICKNESS = 4
FRAME_NUMBER_COLOR = (0, 255, 255)
FRAME_NUMBER_OUTLINE_COLOR = (0, 0, 0)
FRAME_NUMBER_ORIGIN = (20, 60)

STATUS_FONT = cv2.FONT_HERSHEY_SIMPLEX
STATUS_SCALE = 0.7
STATUS_THICKNESS = 2
STATUS_TEXT_COLOR = (255, 255, 255)
STATUS_BG_COLOR = (0, 0, 0)

VEHICLE_CLASSES = ["car", "motorcycle"]
WINDOW_NAME = "manual_ground_truth"

CSV_FIELDS = [
    "vehicle_id", "vehicle_class", "entry_frame", "exit_frame",
    "elapsed_frames", "elapsed_seconds", "manual_speed_kmh",
]


def load_zone(config: dict) -> tuple[float, tuple, tuple]:
    """Same calibration math run_speed.py uses, so a manual ground-truth
    speed is directly comparable to the pipeline's own zone_distance_m."""
    calibration = config["calibration"]
    entry_line = (tuple(calibration["entry_line"][0]), tuple(calibration["entry_line"][1]))
    exit_line = (tuple(calibration["exit_line"][0]), tuple(calibration["exit_line"][1]))
    homography, _ = compute_homography(
        [tuple(p) for p in calibration["image_points"]],
        calibration["world_width_m"], calibration["world_height_m"],
    )
    zone_distance_m = compute_zone_distance(entry_line, exit_line, homography)
    return zone_distance_m, entry_line, exit_line


def read_all_frames(video_path: Path) -> tuple[list, float]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV could not open: {video_path}")

    video_fps = cap.get(cv2.CAP_PROP_FPS)  # FR-13: this file's own FPS, not config
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    return frames, video_fps


def draw_overlay(
    frame, frame_index: int, entry_line: tuple, exit_line: tuple,
    vehicle_id: int, vehicle_class: str, entry_frame: int | None, exit_frame: int | None,
):
    annotated = frame.copy()
    cv2.line(annotated, entry_line[0], entry_line[1], ENTRY_LINE_COLOR, LINE_THICKNESS, cv2.LINE_AA)
    cv2.line(annotated, exit_line[0], exit_line[1], EXIT_LINE_COLOR, LINE_THICKNESS, cv2.LINE_AA)

    # Outline then fill, so the frame number stays readable over any
    # background (road, sky, vehicle).
    cv2.putText(
        annotated, str(frame_index), FRAME_NUMBER_ORIGIN, FRAME_NUMBER_FONT, FRAME_NUMBER_SCALE,
        FRAME_NUMBER_OUTLINE_COLOR, FRAME_NUMBER_THICKNESS + 3, cv2.LINE_AA,
    )
    cv2.putText(
        annotated, str(frame_index), FRAME_NUMBER_ORIGIN, FRAME_NUMBER_FONT, FRAME_NUMBER_SCALE,
        FRAME_NUMBER_COLOR, FRAME_NUMBER_THICKNESS, cv2.LINE_AA,
    )

    status_lines = [
        f"vehicle {vehicle_id} [{vehicle_class}]  (c: toggle class, n: next vehicle, q: save+quit)",
        f"entry: {entry_frame if entry_frame is not None else '-'}   exit: {exit_frame if exit_frame is not None else '-'}",
    ]
    y = frame.shape[0] - 55
    for line in status_lines:
        (text_w, text_h), baseline = cv2.getTextSize(line, STATUS_FONT, STATUS_SCALE, STATUS_THICKNESS)
        cv2.rectangle(annotated, (15, y - text_h - 8), (25 + text_w, y + baseline), STATUS_BG_COLOR, cv2.FILLED)
        cv2.putText(annotated, line, (20, y), STATUS_FONT, STATUS_SCALE, STATUS_TEXT_COLOR, STATUS_THICKNESS, cv2.LINE_AA)
        y += text_h + 20

    return annotated


def finalize_vehicle(vehicle_id: int, vehicle_class: str, entry_frame: int, exit_frame: int, zone_distance_m: float, video_fps: float) -> dict:
    elapsed_frames = abs(exit_frame - entry_frame)
    elapsed_seconds = elapsed_frames / video_fps
    manual_speed_kmh = (zone_distance_m / elapsed_seconds) * 3.6
    return {
        "vehicle_id": vehicle_id,
        "vehicle_class": vehicle_class,
        "entry_frame": entry_frame,
        "exit_frame": exit_frame,
        "elapsed_frames": elapsed_frames,
        "elapsed_seconds": f"{elapsed_seconds:.4f}",
        "manual_speed_kmh": f"{manual_speed_kmh:.4f}",
    }


def write_csv(rows: list[dict], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, help="Path to the video file to annotate")
    parser.add_argument(
        "--config", type=Path, default=DEFAULT_CONFIG_PATH,
        help="Camera config JSON, for entry/exit line pixel coordinates and zone distance",
    )
    parser.add_argument("--csv-output", type=Path, default=None, help="Path to write the ground-truth CSV")
    args = parser.parse_args()

    config = json.loads(args.config.read_text())
    zone_distance_m, entry_line, exit_line = load_zone(config)

    try:
        frames, video_fps = read_all_frames(args.video)
    except RuntimeError as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    if not frames:
        print(f"Error: no frames read from {args.video}")
        sys.exit(1)

    csv_path = args.csv_output or DEFAULT_OUTPUT_CSV_DIR / f"{args.video.stem}_manual_ground_truth.csv"

    print(f"{args.video.name}: {len(frames)} frames @ {video_fps:.4f} fps (FR-13: read from file)")
    print(f"zone_distance_m (from {args.config.name}): {zone_distance_m:.4f}")
    print()
    print(__doc__.split("Controls:")[1])

    current_index = 0
    vehicle_id = 1
    vehicle_class_index = 0
    entry_frame = None
    exit_frame = None
    completed_vehicles: list[dict] = []

    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)

    while True:
        frame = frames[current_index]
        annotated = draw_overlay(
            frame, current_index, entry_line, exit_line,
            vehicle_id, VEHICLE_CLASSES[vehicle_class_index], entry_frame, exit_frame,
        )
        cv2.imshow(WINDOW_NAME, annotated)
        key = cv2.waitKey(0) & 0xFF

        if key == ord("d"):
            current_index = min(current_index + 1, len(frames) - 1)
        elif key == ord("a"):
            current_index = max(current_index - 1, 0)
        elif key == ord("w"):
            current_index = min(current_index + 5, len(frames) - 1)
        elif key == ord("s"):
            current_index = max(current_index - 5, 0)
        elif key == ord("j"):
            raw = input(f"Jump to frame (0-{len(frames) - 1}): ").strip()
            if raw.isdigit():
                current_index = min(max(int(raw), 0), len(frames) - 1)
            else:
                print(f"Not a frame number: {raw!r}")
        elif key == ord("1"):
            entry_frame = current_index
            print(f"vehicle {vehicle_id}: entry_frame = {entry_frame}")
        elif key == ord("2"):
            exit_frame = current_index
            print(f"vehicle {vehicle_id}: exit_frame = {exit_frame}")
        elif key == ord("c"):
            vehicle_class_index = (vehicle_class_index + 1) % len(VEHICLE_CLASSES)
        elif key == ord("n"):
            if entry_frame is None or exit_frame is None or entry_frame == exit_frame:
                print(f"vehicle {vehicle_id}: entry and exit must both be marked, on different frames -- ignored.")
                continue
            completed_vehicles.append(finalize_vehicle(
                vehicle_id, VEHICLE_CLASSES[vehicle_class_index], entry_frame, exit_frame, zone_distance_m, video_fps,
            ))
            print(f"vehicle {vehicle_id}: saved. Starting vehicle {vehicle_id + 1}.")
            vehicle_id += 1
            entry_frame = None
            exit_frame = None
        elif key == ord("q"):
            if entry_frame is not None and exit_frame is not None and entry_frame != exit_frame:
                completed_vehicles.append(finalize_vehicle(
                    vehicle_id, VEHICLE_CLASSES[vehicle_class_index], entry_frame, exit_frame, zone_distance_m, video_fps,
                ))
            elif entry_frame is not None or exit_frame is not None:
                print(f"vehicle {vehicle_id}: incomplete (entry={entry_frame}, exit={exit_frame}) -- discarded, not written.")
            break

    cv2.destroyAllWindows()
    write_csv(completed_vehicles, csv_path)
    print(f"\nWrote {len(completed_vehicles)} vehicle(s) to {csv_path}")


if __name__ == "__main__":
    main()
