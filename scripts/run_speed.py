# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Offline speed-estimation pipeline: read a camera config, run M0.2/M0.3
detection + tracking, feed ground-contact points into line-crossing speed
estimation (FR-12/FR-13), annotate, and write speed records to CSV.

Kept separate from run_offline.py (M0.3, tracking only, no calibration/speed)
so that script stays a stable reference for tracking-only verification.
"""
import argparse
import csv
import json
import statistics
import sys
import time
from collections import Counter, deque
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.calibration.homography import compute_homography, compute_zone_distance  # noqa: E402
from vision.config import (  # noqa: E402
    DEFAULT_INFERENCE_SIZE, MIN_TRACK_DISPLACEMENT_PX, REPROJECTION_ERROR_THRESHOLD_PX, TRACKING_TRAIL_LENGTH,
)
from vision.speed.line_crossing import SpeedEstimator  # noqa: E402
from vision.tracking.tracker import VehicleTracker, track_displacement  # noqa: E402
from vision.video.annotate import annotate_tracking_frame, draw_fps_overlay, draw_speed_label, draw_zone_overlay  # noqa: E402
from vision.video.capture import VideoFileCapture, VideoOpenError  # noqa: E402

DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "yolo11n.pt"
DEFAULT_OUTPUT_VIDEO_DIR = REPO_ROOT / "outputs" / "processed_videos"
DEFAULT_OUTPUT_CSV_DIR = REPO_ROOT / "outputs" / "speed_records"

PROCESSING_FPS_WINDOW = 30
CSV_FIELDS = [
    "track_id", "vehicle_class", "speed_kmh", "direction",
    "entry_frame", "exit_frame", "elapsed_seconds", "zone_distance_m", "quality_flag",
]


def load_calibration(config: dict) -> tuple[float, list[tuple[int, int]], tuple, tuple]:
    """Validate and derive the calibration geometry this run needs.

    Runs the FR-06 reprojection check before any speed estimation happens --
    a camera with an invalid calibration must not silently produce numbers
    (PRD Section 9: "confident, plausible-looking, wrong numbers" is the
    single most dangerous failure mode in this product).
    """
    calibration = config["calibration"]
    image_points = [tuple(p) for p in calibration["image_points"]]
    entry_line = (tuple(calibration["entry_line"][0]), tuple(calibration["entry_line"][1]))
    exit_line = (tuple(calibration["exit_line"][0]), tuple(calibration["exit_line"][1]))

    homography, reprojection_errors_px = compute_homography(
        image_points, calibration["world_width_m"], calibration["world_height_m"]
    )
    for point, error in zip(image_points, reprojection_errors_px):
        if error >= REPROJECTION_ERROR_THRESHOLD_PX:
            raise ValueError(
                f"Calibration REJECTED (FR-06): point {point} reprojection error "
                f"{error:.4f}px >= {REPROJECTION_ERROR_THRESHOLD_PX}px"
            )

    zone_distance_m = compute_zone_distance(entry_line, exit_line, homography)
    return zone_distance_m, image_points, entry_line, exit_line


def find_ghost_track_ids(video_path: Path, model_path: Path, imgsz: int) -> tuple[set[int], float]:
    """Pre-pass: track the whole video once, and flag any track_id whose
    first-to-last ground-contact displacement is under
    MIN_TRACK_DISPLACEMENT_PX as a parked vehicle / flicker artefact.

    Run before speed estimation, not during it -- a track's total
    displacement isn't known until it's finished, so this can't be decided
    frame-by-frame in the same pass without either delaying every real
    crossing or re-deciding retroactively (see the DTNTF diagnosis:
    outputs/debug/crossing_debug.jpg).

    Also returns this video file's own FPS (FR-13: the file's declared FPS,
    not a value stored in the camera config -- different recordings from the
    same camera have been confirmed to carry different FPS, e.g. DTNTF=29.83,
    DTNTF_2=29.58, DTNTF_3=30.0).
    """
    tracker = VehicleTracker(model_path, imgsz)
    points_by_track: dict[int, list[tuple[int, int]]] = {}
    with VideoFileCapture(video_path) as capture:
        video_fps = capture.fps
        for frame in capture.frames():
            for vehicle in tracker.track(frame):
                points_by_track.setdefault(vehicle.track_id, []).append(vehicle.ground_contact_point)

    ghost_ids = {
        track_id for track_id, points in points_by_track.items()
        if track_displacement(points) < MIN_TRACK_DISPLACEMENT_PX
    }
    return ghost_ids, video_fps


def process_video(
    video_path: Path,
    tracker: VehicleTracker,
    speed_estimator: SpeedEstimator,
    quad_points: list[tuple[int, int]],
    entry_line: tuple,
    exit_line: tuple,
    direction_labels: dict[str, str],
    output_video_path: Path,
    display: bool,
    ghost_track_ids: set[int],
) -> list:
    """Run detection + tracking + speed estimation over one video. Returns
    the list of completed SpeedRecords, in completion order.

    ghost_track_ids (from find_ghost_track_ids) are still tracked and drawn
    normally -- only excluded from speed_estimator.update() -- so a parked
    motorcycle near the entry line can't produce a false crossing.
    """
    records = []
    completed_by_track_id: dict[int, object] = {}
    trails: dict[int, deque[tuple[int, int]]] = {}
    frame_durations: deque[float] = deque(maxlen=PROCESSING_FPS_WINDOW)

    with VideoFileCapture(video_path) as capture:
        video_fps = speed_estimator.video_fps
        width, height = capture.resolution

        output_video_path.parent.mkdir(parents=True, exist_ok=True)
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(output_video_path), fourcc, video_fps, (width, height))
        if not writer.isOpened():
            raise RuntimeError(f"Could not open output file for writing: {output_video_path}")

        frame_index = 0
        pipeline_start = time.perf_counter()
        try:
            for frame in capture.frames():
                frame_start = time.perf_counter()

                tracked_vehicles = tracker.track(frame)
                for vehicle in tracked_vehicles:
                    trail = trails.setdefault(vehicle.track_id, deque(maxlen=TRACKING_TRAIL_LENGTH))
                    trail.append(vehicle.ground_contact_point)

                    if vehicle.track_id in ghost_track_ids:
                        continue

                    record = speed_estimator.update(
                        vehicle.track_id, vehicle.ground_contact_point, frame_index,
                        vehicle_class=vehicle.class_name, confidence=vehicle.confidence,
                    )
                    if record is not None:
                        records.append(record)
                        completed_by_track_id[vehicle.track_id] = record
                        direction_label = direction_labels[record.direction]
                        print(
                            f"Track {record.track_id} ({vehicle.class_name}): {record.speed_kmh:.1f} km/h "
                            f"[{direction_label}] (frames {record.entry_frame}-{record.exit_frame})"
                        )

                annotated = annotate_tracking_frame(frame, tracked_vehicles, trails)
                draw_zone_overlay(annotated, quad_points, entry_line, exit_line)
                for vehicle in tracked_vehicles:
                    record = completed_by_track_id.get(vehicle.track_id)
                    if record is not None:
                        draw_speed_label(
                            annotated, vehicle.box, f"{record.speed_kmh:.1f} km/h",
                            implausible=(record.status == "implausible"),
                        )

                frame_durations.append(time.perf_counter() - frame_start)
                window_total = sum(frame_durations)
                processing_fps = len(frame_durations) / window_total if window_total > 0 else 0.0
                draw_fps_overlay(annotated, video_fps, processing_fps)

                writer.write(annotated)
                if display:
                    cv2.imshow("run_speed", annotated)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break

                frame_index += 1
        finally:
            writer.release()
            if display:
                cv2.destroyAllWindows()

    elapsed = time.perf_counter() - pipeline_start
    print(f"\n{video_path.name}: {frame_index} frames in {elapsed:.2f}s -> annotated video at {output_video_path}")
    return records, frame_index, elapsed


def write_csv(records: list, zone_distance_m: float, direction_labels: dict[str, str], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for record in records:
            writer.writerow({
                "track_id": record.track_id,
                "vehicle_class": record.vehicle_class,
                "speed_kmh": f"{record.speed_kmh:.4f}",
                "direction": direction_labels[record.direction],
                "entry_frame": record.entry_frame,
                "exit_frame": record.exit_frame,
                "elapsed_seconds": f"{record.elapsed_seconds:.4f}",
                "zone_distance_m": f"{zone_distance_m:.4f}",
                "quality_flag": record.status,
            })


def print_summary(
    records: list, incomplete_count: int, direction_labels: dict[str, str],
    total_frames: int, total_elapsed: float,
) -> None:
    # FR-12: implausible speeds are excluded from statistics, but still
    # stored (write_csv already wrote them).
    plausible_speeds = [r.speed_kmh for r in records if r.status == "plausible"]
    implausible_count = sum(1 for r in records if r.status == "implausible")
    direction_counts = Counter(direction_labels[r.direction] for r in records)
    processing_fps = total_frames / total_elapsed if total_elapsed > 0 else 0.0

    print()
    print("=" * 50)
    print("SUMMARY")
    print("=" * 50)
    print(f"vehicles completed the zone:      {len(records)}")
    print(f"vehicles entered but incomplete:  {incomplete_count} (timed out)")
    if plausible_speeds:
        print("speed (km/h, plausible records only, FR-12):")
        print(f"  min:    {min(plausible_speeds):.1f}")
        print(f"  max:    {max(plausible_speeds):.1f}")
        print(f"  mean:   {statistics.mean(plausible_speeds):.1f}")
        print(f"  median: {statistics.median(plausible_speeds):.1f}")
    else:
        print("speed (km/h, plausible records only, FR-12): (none)")
    print("count per direction:")
    for label, count in sorted(direction_counts.items()):
        print(f"  {label:<10} {count}")
    print(f"flagged implausible:              {implausible_count}")
    print(f"total frames processed:           {total_frames}")
    print(f"wall-clock elapsed:                {total_elapsed:.2f}s")
    print(f"average processing FPS:            {processing_fps:.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, help="Path to a camera config JSON (e.g. configs/cameras/dtntf.json)")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Path to YOLO weights")
    parser.add_argument("--imgsz", type=int, default=DEFAULT_INFERENCE_SIZE, help="Inference image size")
    parser.add_argument("--csv-output", type=Path, default=None, help="Path to write speed records CSV")
    parser.add_argument(
        "--display", action=argparse.BooleanOptionalAction, default=False,
        help="Show frames in a window (default: off)",
    )
    args = parser.parse_args()

    config = json.loads(args.config.read_text())

    try:
        zone_distance_m, quad_points, entry_line, exit_line = load_calibration(config)
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    direction_labels = {"direction_a": config["direction_a_label"], "direction_b": config["direction_b_label"]}
    csv_path = args.csv_output or DEFAULT_OUTPUT_CSV_DIR / f"{config['camera_name'].lower()}_speeds.csv"

    print(f"Camera: {config['camera_name']}")
    print(f"Zone distance (FR-08): {zone_distance_m:.4f}m")
    print()

    all_records = []
    incomplete_count = 0
    total_frames = 0
    total_elapsed = 0.0

    try:
        for video_rel_path in config["source_videos"]:
            video_path = REPO_ROOT / video_rel_path

            ghost_track_ids, video_fps = find_ghost_track_ids(video_path, args.model, args.imgsz)
            print(
                f"{video_path.name}: FPS read from file (FR-13, not from config): {video_fps}"
            )
            print(
                f"{video_path.name}: {len(ghost_track_ids)} track(s) excluded as parked/flicker "
                f"(< {MIN_TRACK_DISPLACEMENT_PX}px total displacement): {sorted(ghost_track_ids)}"
            )

            tracker = VehicleTracker(args.model, args.imgsz)
            speed_estimator = SpeedEstimator(entry_line, exit_line, zone_distance_m, video_fps)

            output_video_path = DEFAULT_OUTPUT_VIDEO_DIR / f"{video_path.stem}_speed.mp4"
            records, frame_count, elapsed = process_video(
                video_path, tracker, speed_estimator, quad_points, entry_line, exit_line,
                direction_labels, output_video_path, args.display, ghost_track_ids,
            )
            all_records.extend(records)
            incomplete_count += len(speed_estimator.timed_out_tracks) + len(speed_estimator.pending_track_ids())
            total_frames += frame_count
            total_elapsed += elapsed
    except (FileNotFoundError, VideoOpenError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    write_csv(all_records, zone_distance_m, direction_labels, csv_path)
    print(f"\nWrote {len(all_records)} speed records to {csv_path}")

    print_summary(all_records, incomplete_count, direction_labels, total_frames, total_elapsed)


if __name__ == "__main__":
    main()
