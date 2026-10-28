# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Offline tracking pipeline: read a video, detect and track vehicles frame
by frame, annotate, and display and/or write the result.

M0.3 scope: tracking (FR-10, FR-11) integrated into the full-video loop.
No speed estimation, no calibration (M0.4).
"""
import argparse
import sys
import time
from collections import Counter, deque
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.config import DEFAULT_INFERENCE_SIZE, TRACKING_TRAIL_LENGTH  # noqa: E402
from vision.tracking.tracker import VehicleTracker  # noqa: E402
from vision.video.annotate import annotate_tracking_frame, draw_fps_overlay  # noqa: E402
from vision.video.capture import VideoFileCapture, VideoOpenError  # noqa: E402

DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "yolo11n.pt"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "outputs" / "processed_videos"

# "Moving average over the last 30 frames" for processing FPS -- computed as
# (frames in window) / (total time in window), not an average of per-frame
# instantaneous rates, which would overweight occasional fast frames.
PROCESSING_FPS_WINDOW = 30

# A track that only ever matched a handful of frames is more likely a
# flicker/false track (see M0.3 test_tracking.py findings) than a real
# vehicle traversal -- reported separately in the summary so it's visible
# without eyeballing the annotated video.
SHORT_TRACK_FRAME_THRESHOLD = 5


def run(capture: VideoFileCapture, tracker: VehicleTracker, output_path: Path, args: argparse.Namespace) -> None:
    video_fps = capture.fps
    width, height = capture.resolution

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(output_path), fourcc, video_fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError(f"Could not open output file for writing: {output_path}")

    frame_durations: deque[float] = deque(maxlen=PROCESSING_FPS_WINDOW)
    class_counts: Counter[str] = Counter()
    track_frame_counts: Counter[int] = Counter()
    trails: dict[int, deque[tuple[int, int]]] = {}
    frame_count = 0
    quit_requested = False

    pipeline_start = time.perf_counter()

    try:
        for frame in capture.frames():
            frame_start = time.perf_counter()

            tracked_vehicles = tracker.track(frame)
            for vehicle in tracked_vehicles:
                class_counts[vehicle.class_name] += 1
                track_frame_counts[vehicle.track_id] += 1
                trail = trails.setdefault(vehicle.track_id, deque(maxlen=TRACKING_TRAIL_LENGTH))
                trail.append(vehicle.ground_contact_point)

            annotated = annotate_tracking_frame(frame, tracked_vehicles, trails)

            frame_duration = time.perf_counter() - frame_start
            frame_durations.append(frame_duration)
            window_total = sum(frame_durations)
            processing_fps = len(frame_durations) / window_total if window_total > 0 else 0.0

            draw_fps_overlay(annotated, video_fps, processing_fps)

            writer.write(annotated)

            if args.display:
                cv2.imshow("run_offline", annotated)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    quit_requested = True
                    break

            frame_count += 1
    finally:
        writer.release()
        if args.display:
            cv2.destroyAllWindows()

    elapsed = time.perf_counter() - pipeline_start
    avg_processing_fps = frame_count / elapsed if elapsed > 0 else 0.0

    unique_track_ids = len(track_frame_counts)
    short_tracks = sorted(
        track_id for track_id, count in track_frame_counts.items() if count < SHORT_TRACK_FRAME_THRESHOLD
    )
    avg_track_duration = (
        sum(track_frame_counts.values()) / unique_track_ids if unique_track_ids > 0 else 0.0
    )

    print()
    print("=" * 50)
    print("SUMMARY")
    print("=" * 50)
    print(f"video:                     {args.video.name}")
    print(f"output:                    {output_path}")
    if quit_requested:
        print("stopped early:             yes ('q' pressed)")
    print(f"total frames processed:    {frame_count}")
    print(f"wall-clock elapsed:        {elapsed:.2f}s")
    print(f"average processing FPS:    {avg_processing_fps:.2f}  (compare against M0.2's detection-only FPS for tracking overhead)")
    print(f"unique track IDs assigned: {unique_track_ids}")
    print(f"tracks < {SHORT_TRACK_FRAME_THRESHOLD} frames (likely noise): {len(short_tracks)} -> {short_tracks}")
    print(f"average track duration:   {avg_track_duration:.1f} frames")
    print("detections by class:")
    if class_counts:
        for class_name, count in sorted(class_counts.items()):
            print(f"  {class_name:<10} {count}")
    else:
        print("  (none)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Path to the input video file")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Path to write the annotated video to (default: outputs/processed_videos/<video-stem>_tracked.mp4)",
    )
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Path to YOLO weights")
    parser.add_argument("--imgsz", type=int, default=DEFAULT_INFERENCE_SIZE, help="Inference image size")
    parser.add_argument(
        "--display",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Show frames in a window (default: on; use --no-display on a headless machine)",
    )
    args = parser.parse_args()

    output_path = args.output or DEFAULT_OUTPUT_DIR / f"{args.video.stem}_tracked.mp4"

    try:
        with VideoFileCapture(args.video) as capture:
            tracker = VehicleTracker(args.model, args.imgsz)
            run(capture, tracker, output_path, args)
    except (FileNotFoundError, VideoOpenError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
