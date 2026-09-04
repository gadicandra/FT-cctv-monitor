"""Offline detection pipeline: read a video, detect vehicles frame by frame,
annotate, and display and/or write the result.

M0.2 scope: detection only. No tracking (M0.3), no speed estimation (M0.4).
"""
import argparse
import sys
import time
from collections import Counter, deque
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.config import DEFAULT_CONFIDENCE_THRESHOLD, DEFAULT_INFERENCE_SIZE  # noqa: E402
from vision.detection.detector import VehicleDetector  # noqa: E402
from vision.video.annotate import annotate_frame, draw_fps_overlay  # noqa: E402
from vision.video.capture import VideoFileCapture, VideoOpenError  # noqa: E402

DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "yolo11n.pt"

# "Moving average over the last 30 frames" for processing FPS -- computed as
# (frames in window) / (total time in window), not an average of per-frame
# instantaneous rates, which would overweight occasional fast frames.
PROCESSING_FPS_WINDOW = 30


def run(capture: VideoFileCapture, detector: VehicleDetector, args: argparse.Namespace) -> None:
    video_fps = capture.fps
    width, height = capture.resolution

    writer = None
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(args.output), fourcc, video_fps, (width, height))
        if not writer.isOpened():
            raise RuntimeError(f"Could not open output file for writing: {args.output}")

    frame_durations: deque[float] = deque(maxlen=PROCESSING_FPS_WINDOW)
    class_counts: Counter[str] = Counter()
    frame_count = 0
    quit_requested = False

    pipeline_start = time.perf_counter()

    try:
        for frame in capture.frames():
            frame_start = time.perf_counter()

            detections = detector.detect(frame)
            for det in detections:
                class_counts[det.class_name] += 1

            annotated = annotate_frame(frame, detections)

            frame_duration = time.perf_counter() - frame_start
            frame_durations.append(frame_duration)
            window_total = sum(frame_durations)
            processing_fps = len(frame_durations) / window_total if window_total > 0 else 0.0

            draw_fps_overlay(annotated, video_fps, processing_fps)

            if writer is not None:
                writer.write(annotated)

            if args.display:
                cv2.imshow("run_offline", annotated)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    quit_requested = True
                    break

            frame_count += 1
    finally:
        if writer is not None:
            writer.release()
        if args.display:
            cv2.destroyAllWindows()

    elapsed = time.perf_counter() - pipeline_start
    avg_processing_fps = frame_count / elapsed if elapsed > 0 else 0.0

    print()
    print("=" * 50)
    print("SUMMARY")
    print("=" * 50)
    print(f"video:                  {args.video.name}")
    if quit_requested:
        print("stopped early:          yes ('q' pressed)")
    print(f"total frames processed: {frame_count}")
    print(f"wall-clock elapsed:     {elapsed:.2f}s")
    print(f"average processing FPS: {avg_processing_fps:.2f}")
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
        "--output", type=Path, default=None, help="Optional path to write the annotated video to"
    )
    parser.add_argument(
        "--confidence", type=float, default=DEFAULT_CONFIDENCE_THRESHOLD, help="Confidence threshold"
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

    try:
        with VideoFileCapture(args.video) as capture:
            detector = VehicleDetector(args.model, args.confidence, args.imgsz)
            run(capture, detector, args)
    except (FileNotFoundError, VideoOpenError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
