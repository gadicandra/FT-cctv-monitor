"""Run vehicle detection on a single frame from a video and save an annotated JPEG.

M0.2 scope: single-frame detection only. No tracking, no full video loop.
"""
import argparse
import sys
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.config import DEFAULT_CONFIDENCE_THRESHOLD, DEFAULT_INFERENCE_SIZE  # noqa: E402
from vision.detection.detector import VehicleDetector  # noqa: E402
from vision.video.annotate import annotate_frame  # noqa: E402
from vision.video.capture import VideoFileCapture  # noqa: E402

DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "yolo11n.pt"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "outputs"


def read_frame_at(capture: VideoFileCapture, index: int):
    if not (0 <= index < capture.frame_count):
        raise SystemExit(f"Frame index {index} out of range (frame_count={capture.frame_count})")
    for i, frame in enumerate(capture.frames()):
        if i == index:
            return frame
    raise SystemExit(f"Could not read frame {index} (video ended early)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Path to the video file")
    parser.add_argument("--frame-index", type=int, default=0, help="Frame index to detect on (default: 0)")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Path to YOLO weights")
    parser.add_argument(
        "--confidence", type=float, default=DEFAULT_CONFIDENCE_THRESHOLD, help="Confidence threshold"
    )
    parser.add_argument("--imgsz", type=int, default=DEFAULT_INFERENCE_SIZE, help="Inference image size")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output JPEG path (default: outputs/<video-stem>_frame<index>_detected.jpg)",
    )
    args = parser.parse_args()

    with VideoFileCapture(args.video) as capture:
        frame = read_frame_at(capture, args.frame_index)

    detector = VehicleDetector(args.model, args.confidence, args.imgsz)
    detections = detector.detect(frame)
    annotated = annotate_frame(frame, detections)

    output_path = args.output or DEFAULT_OUTPUT_DIR / f"{args.video.stem}_frame{args.frame_index}_detected.jpg"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), annotated)

    print(f"{len(detections)} vehicle(s) detected in frame {args.frame_index} of {args.video.name}:")
    for det in detections:
        print(f"  {det.class_name:<10} conf={det.confidence:.2f}  box={det.box}")
    print(f"Saved annotated frame to {output_path}")


if __name__ == "__main__":
    main()
