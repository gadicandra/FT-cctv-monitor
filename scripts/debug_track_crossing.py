# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Pure diagnosis tool (M0.5): print/inspect one track's ground-contact
points and line-crossing decisions frame by frame, and dump a range of
annotated JPEGs, so a human can visually cross-check the pipeline's crossing
decision against the raw video.

Does not modify vision/ or scripts/run_speed.py -- this script only imports
and calls their existing, unmodified functions (VehicleTracker.track(),
crosses_line(), crosses_line_carrying_forward(), SpeedEstimator) to observe
what they actually did.
"""
import argparse
import json
import sys
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.calibration.homography import compute_homography, compute_zone_distance  # noqa: E402
from vision.config import DEFAULT_INFERENCE_SIZE  # noqa: E402
from vision.speed.line_crossing import SpeedEstimator, crosses_line, crosses_line_carrying_forward  # noqa: E402
from vision.tracking.tracker import VehicleTracker  # noqa: E402
from vision.video.capture import VideoFileCapture  # noqa: E402

DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "yolo11n.pt"
DEFAULT_CONFIG_PATH = REPO_ROOT / "configs" / "cameras" / "dtntf.json"
DEFAULT_DEBUG_FRAMES_DIR = REPO_ROOT / "outputs" / "debug" / "kecepatan_frames"

ENTRY_LINE_COLOR = (255, 0, 0)   # blue (BGR) -- matches vision/video/annotate.py
EXIT_LINE_COLOR = (0, 0, 255)    # red (BGR)
LINE_THICKNESS = 2
GCP_MARK_RADIUS = 10
GCP_MARK_COLOR = (0, 255, 0)     # bright green, large, so it stands out from the lines
FRAME_NUMBER_FONT = cv2.FONT_HERSHEY_SIMPLEX
FRAME_NUMBER_SCALE = 1.5
FRAME_NUMBER_THICKNESS = 3
FRAME_NUMBER_COLOR = (0, 255, 255)
NOT_DETECTED_COLOR = (0, 0, 255)


def load_zone(config: dict) -> tuple[float, tuple, tuple]:
    """Same calibration math run_speed.py uses -- entry_line, exit_line,
    zone_distance_m, unchanged."""
    calibration = config["calibration"]
    entry_line = (tuple(calibration["entry_line"][0]), tuple(calibration["entry_line"][1]))
    exit_line = (tuple(calibration["exit_line"][0]), tuple(calibration["exit_line"][1]))
    homography, _ = compute_homography(
        [tuple(p) for p in calibration["image_points"]],
        calibration["world_width_m"], calibration["world_height_m"],
    )
    zone_distance_m = compute_zone_distance(entry_line, exit_line, homography)
    return zone_distance_m, entry_line, exit_line


def draw_debug_frame(frame, frame_index: int, entry_line: tuple, exit_line: tuple, gcp: tuple[int, int] | None) -> None:
    """Mutates frame in place: entry/exit lines, frame number, and (if
    detected this frame) the ground-contact point as a large marked dot."""
    cv2.line(frame, entry_line[0], entry_line[1], ENTRY_LINE_COLOR, LINE_THICKNESS, cv2.LINE_AA)
    cv2.line(frame, exit_line[0], exit_line[1], EXIT_LINE_COLOR, LINE_THICKNESS, cv2.LINE_AA)

    cv2.putText(
        frame, f"frame {frame_index}", (20, 50), FRAME_NUMBER_FONT, FRAME_NUMBER_SCALE,
        (0, 0, 0), FRAME_NUMBER_THICKNESS + 3, cv2.LINE_AA,
    )
    cv2.putText(
        frame, f"frame {frame_index}", (20, 50), FRAME_NUMBER_FONT, FRAME_NUMBER_SCALE,
        FRAME_NUMBER_COLOR, FRAME_NUMBER_THICKNESS, cv2.LINE_AA,
    )

    if gcp is not None:
        cv2.circle(frame, gcp, GCP_MARK_RADIUS, GCP_MARK_COLOR, cv2.FILLED)
        cv2.circle(frame, gcp, GCP_MARK_RADIUS, (0, 0, 0), 2)
        cv2.putText(
            frame, f"gcp {gcp}", (gcp[0] + 15, gcp[1]), FRAME_NUMBER_FONT, 0.6,
            GCP_MARK_COLOR, 2, cv2.LINE_AA,
        )
    else:
        cv2.putText(
            frame, "track not detected this frame", (20, 90), FRAME_NUMBER_FONT, 0.7,
            NOT_DETECTED_COLOR, 2, cv2.LINE_AA,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Path to the video file to diagnose")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="Camera config JSON")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Path to YOLO weights")
    parser.add_argument("--imgsz", type=int, default=DEFAULT_INFERENCE_SIZE, help="Inference image size")
    parser.add_argument("--track-id", type=int, default=33, help="Track ID to diagnose")
    parser.add_argument("--dump-frame-start", type=int, default=220, help="First frame to save as a debug JPEG")
    parser.add_argument("--dump-frame-end", type=int, default=260, help="Last frame (inclusive) to save as a debug JPEG")
    parser.add_argument("--dump-dir", type=Path, default=DEFAULT_DEBUG_FRAMES_DIR, help="Directory to save debug JPEGs")
    args = parser.parse_args()

    config = json.loads(args.config.read_text())
    zone_distance_m, entry_line, exit_line = load_zone(config)

    print(f"config: {args.config}")
    print(f"entry_line: {entry_line}   exit_line: {exit_line}   zone_distance_m: {zone_distance_m:.4f}")
    print(f"track_id under diagnosis: {args.track_id}")
    print()

    tracker = VehicleTracker(args.model, args.imgsz)

    # Real SpeedEstimator, fed only this one track's points, as a cross-check
    # that this script reproduces exactly what run_speed.py recorded.
    video_fps_holder: list[float] = []
    with VideoFileCapture(args.video) as capture:
        video_fps = capture.fps
        speed_estimator = SpeedEstimator(entry_line, exit_line, zone_distance_m, video_fps)

        track_points: list[tuple[int, int, int]] = []  # (frame_index, x, y)
        dump_frames: dict[int, tuple] = {}  # frame_index -> (raw_frame, gcp or None)

        frame_index = 0
        for frame in capture.frames():
            tracked_vehicles = tracker.track(frame)
            gcp_this_frame = None
            for vehicle in tracked_vehicles:
                if vehicle.track_id == args.track_id:
                    gcp_this_frame = vehicle.ground_contact_point
                    track_points.append((frame_index, gcp_this_frame[0], gcp_this_frame[1]))
                    speed_estimator.update(
                        vehicle.track_id, vehicle.ground_contact_point, frame_index,
                        vehicle_class=vehicle.class_name, confidence=vehicle.confidence,
                    )
            if args.dump_frame_start <= frame_index <= args.dump_frame_end:
                dump_frames[frame_index] = (frame.copy(), gcp_this_frame)
            frame_index += 1

    if not track_points:
        print(f"track_id {args.track_id} was never detected in {args.video}.")
        sys.exit(1)

    first_frame, first_x, first_y = track_points[0]
    last_frame, last_x, last_y = track_points[-1]
    print(f"track {args.track_id}: first detected frame {first_frame} ({first_x}, {first_y}), "
          f"last detected frame {last_frame} ({last_x}, {last_y})")
    print(f"track {args.track_id}: detected in {len(track_points)} frame(s) "
          f"out of {last_frame - first_frame + 1} frames in that span "
          f"({last_frame - first_frame + 1 - len(track_points)} gap(s))")
    print()

    # --- 1 & 2: ground-contact point and crosses_line() per frame ---
    # Reference points replicate vision/speed/line_crossing.py::_PendingTrack
    # exactly (first point the track is seen at, then carried forward per
    # crosses_line_carrying_forward's own rule) -- this is the literal
    # per-frame boolean SpeedEstimator.update() computed internally.
    entry_reference_point = (track_points[0][1], track_points[0][2])
    exit_reference_point = (track_points[0][1], track_points[0][2])

    print("=" * 100)
    print(f"{'frame':>6} {'gcp_x':>7} {'gcp_y':>7} {'crossed_entry':>14} {'crossed_exit':>13}")
    print("=" * 100)
    entry_crossing_pair: tuple[int, int] | None = None  # (prev_frame, frame) where crossed_entry first True
    exit_crossing_pair: tuple[int, int] | None = None
    for i, (frame_index, x, y) in enumerate(track_points):
        gcp = (x, y)
        if i == 0:
            crossed_entry, crossed_exit = False, False  # first point only initializes the reference
        else:
            crossed_entry, entry_reference_point = crosses_line_carrying_forward(
                entry_reference_point, gcp, *entry_line
            )
            crossed_exit, exit_reference_point = crosses_line_carrying_forward(
                exit_reference_point, gcp, *exit_line
            )
            if crossed_entry and entry_crossing_pair is None:
                entry_crossing_pair = (track_points[i - 1][0], frame_index)
            if crossed_exit and exit_crossing_pair is None:
                exit_crossing_pair = (track_points[i - 1][0], frame_index)
        flag = "  <-- entry" if crossed_entry else ("  <-- exit" if crossed_exit else "")
        print(f"{frame_index:>6} {x:>7} {y:>7} {str(crossed_entry):>14} {str(crossed_exit):>13}{flag}")

    # --- 3: the actual entry/exit crossing frame pairs, auto-detected above
    # (not hardcoded) -- whichever (prev_frame, frame) pair first flipped
    # crossed_entry/crossed_exit to True in the loop above. ---
    points_by_frame = {f: (x, y) for f, x, y in track_points}
    print()
    print("=" * 100)
    print("Specific frame pairs pipeline used for the recorded entry/exit crossing")
    print("=" * 100)
    for label, line, frame_pair in [
        ("entry", entry_line, entry_crossing_pair),
        ("exit", exit_line, exit_crossing_pair),
    ]:
        if frame_pair is None:
            print(f"\n{label} line check: never crossed for this track.")
            continue
        frame_a, frame_b = frame_pair
        point_a = points_by_frame.get(frame_a)
        point_b = points_by_frame.get(frame_b)
        print(f"\n{label} line check, frames {frame_a} -> {frame_b}:")
        print(f"  frame {frame_a}: gcp = {point_a if point_a is not None else '(track not detected this frame)'}")
        print(f"  frame {frame_b}: gcp = {point_b if point_b is not None else '(track not detected this frame)'}")
        if point_a is not None and point_b is not None:
            result = crosses_line(point_a, point_b, *line)
            print(f"  crosses_line(frame_{frame_a}, frame_{frame_b}, {label}_line) = {result}")
        else:
            print("  crosses_line() not evaluated -- one endpoint has no detection this frame.")

    # Cross-check against the real SpeedEstimator's own recorded result.
    print()
    print("=" * 100)
    print("Cross-check: SpeedEstimator (same code path as run_speed.py) for this track")
    print("=" * 100)
    pending = speed_estimator._tracks.get(args.track_id)
    if pending is not None and pending.completed:
        print(f"  entry_frame={pending.entry_frame}  exit_frame={pending.exit_frame}  (recorded by SpeedEstimator.update())")
    elif pending is not None:
        print(f"  not completed -- entry_frame={pending.entry_frame}  exit_frame={pending.exit_frame}")
    else:
        print("  no pending/completed track state found (track may have completed and been cleared, or never crossed either line)")

    # --- 4: dump annotated JPEGs for the requested frame range ---
    args.dump_dir.mkdir(parents=True, exist_ok=True)
    saved = 0
    for frame_index in range(args.dump_frame_start, args.dump_frame_end + 1):
        if frame_index not in dump_frames:
            continue  # video ended before this frame
        raw_frame, gcp = dump_frames[frame_index]
        annotated = raw_frame.copy()
        draw_debug_frame(annotated, frame_index, entry_line, exit_line, gcp)
        out_path = args.dump_dir / f"frame_{frame_index:04d}.jpg"
        cv2.imwrite(str(out_path), annotated)
        saved += 1

    print()
    print(f"Saved {saved} debug JPEG(s) to {args.dump_dir}")


if __name__ == "__main__":
    main()
