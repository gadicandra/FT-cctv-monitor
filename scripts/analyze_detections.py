# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Analyze the per-class confidence distribution of YOLO detections on a video,
and save the lowest-confidence crops so a human can judge whether they are
real vehicles or false positives.

Diagnostic tool to inform the confidence thresholds in vision/config.py
(CLASS_CONFIDENCE_THRESHOLDS) -- it does not read or write them itself.
Uses the same VehicleDetector as the production pipeline, so the numbers
here reflect exactly what vision/config.py's current thresholds let through.

M0.2 scope: read-only analysis. No tracking, no speed estimation.
"""
import argparse
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.config import DEFAULT_INFERENCE_SIZE, VEHICLE_CLASS_IDS  # noqa: E402
from vision.detection.detector import VehicleDetector  # noqa: E402
from vision.video.capture import VideoFileCapture, VideoOpenError  # noqa: E402

DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "yolo11n.pt"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "outputs" / "low_confidence_crops"

CONFIDENCE_BIN_EDGES = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]  # 7 edges -> the 8 requested ranges

DEFAULT_CROPS_PER_CLASS = 20


@dataclass
class DetectionRecord:
    class_name: str
    confidence: float
    frame_index: int
    box: tuple[int, int, int, int]


def bin_label(index: int) -> str:
    if index == 0:
        return f"<{CONFIDENCE_BIN_EDGES[0]:.1f}"
    if index == len(CONFIDENCE_BIN_EDGES):
        return f"{CONFIDENCE_BIN_EDGES[-1]:.1f}-1.0"
    return f"{CONFIDENCE_BIN_EDGES[index - 1]:.1f}-{CONFIDENCE_BIN_EDGES[index]:.1f}"


def bin_index(confidence: float) -> int:
    """Which of the 8 requested ranges (<0.3, 0.3-0.4, ..., 0.9-1.0) this confidence falls in."""
    for i, edge in enumerate(CONFIDENCE_BIN_EDGES):
        if confidence < edge:
            return i
    return len(CONFIDENCE_BIN_EDGES)  # >= 0.9, the top bin (0.9-1.0)


def collect_detections(capture: VideoFileCapture, detector: VehicleDetector) -> list[DetectionRecord]:
    """Pass 1: run detection on every frame and record class/confidence/box/frame index.

    Frame images are not kept here -- for a video this size that's cheap to
    re-read in pass 2, and holding every frame in memory is not.
    """
    records = []
    for frame_index, frame in enumerate(capture.frames()):
        for det in detector.detect(frame):
            records.append(
                DetectionRecord(
                    class_name=det.class_name,
                    confidence=det.confidence,
                    frame_index=frame_index,
                    box=det.box,
                )
            )
    return records


def print_distribution(records: list[DetectionRecord]) -> None:
    by_class: dict[str, list[float]] = defaultdict(list)
    for rec in records:
        by_class[rec.class_name].append(rec.confidence)

    print()
    print("=" * 60)
    print("CONFIDENCE DISTRIBUTION (vision/config.py CLASS_CONFIDENCE_THRESHOLDS applied)")
    print("=" * 60)

    for class_name in VEHICLE_CLASS_IDS.values():
        confidences = by_class.get(class_name, [])
        print(f"\n{class_name}")
        if not confidences:
            print("  no detections")
            continue

        print(f"  count:   {len(confidences)}")
        print(f"  min:     {min(confidences):.3f}")
        print(f"  mean:    {statistics.mean(confidences):.3f}")
        print(f"  median:  {statistics.median(confidences):.3f}")
        print(f"  max:     {max(confidences):.3f}")

        counts = [0] * (len(CONFIDENCE_BIN_EDGES) + 1)
        for c in confidences:
            counts[bin_index(c)] += 1
        for i, count in enumerate(counts):
            print(f"    {bin_label(i):<9} {count}")


def save_low_confidence_crops(
    capture_path: Path,
    records: list[DetectionRecord],
    crops_per_class: int,
    output_dir: Path,
) -> list[Path]:
    """Pass 2: re-read the video and save a JPEG crop for the N lowest-confidence
    detections in each class, named `<class>_<confidence>_frame<index>.jpg`.
    """
    by_class: dict[str, list[DetectionRecord]] = defaultdict(list)
    for rec in records:
        by_class[rec.class_name].append(rec)

    wanted: dict[int, list[DetectionRecord]] = defaultdict(list)
    for class_name, class_records in by_class.items():
        worst = sorted(class_records, key=lambda r: r.confidence)[:crops_per_class]
        for rec in worst:
            wanted[rec.frame_index].append(rec)

    if not wanted:
        return []

    output_dir.mkdir(parents=True, exist_ok=True)
    saved_paths = []
    used_filenames: set[str] = set()

    with VideoFileCapture(capture_path) as capture:
        for frame_index, frame in enumerate(capture.frames()):
            recs_here = wanted.get(frame_index)
            if not recs_here:
                continue
            for rec in recs_here:
                x1, y1, x2, y2 = rec.box
                crop = frame[max(y1, 0):y2, max(x1, 0):x2]

                filename = f"{rec.class_name}_{rec.confidence:.2f}_frame{frame_index:04d}.jpg"
                if filename in used_filenames:
                    filename = f"{rec.class_name}_{rec.confidence:.3f}_frame{frame_index:04d}.jpg"
                used_filenames.add(filename)

                path = output_dir / filename
                cv2.imwrite(str(path), crop)
                saved_paths.append(path)

    return saved_paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "video",
        type=Path,
        nargs="?",
        default=REPO_ROOT / "datasets" / "videos" / "video1_dev.mp4",
        help="Path to the input video file (default: datasets/videos/video1_dev.mp4)",
    )
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Path to YOLO weights")
    parser.add_argument("--imgsz", type=int, default=DEFAULT_INFERENCE_SIZE, help="Inference image size")
    parser.add_argument(
        "--crops-per-class",
        type=int,
        default=DEFAULT_CROPS_PER_CLASS,
        help="Number of lowest-confidence crops to save per class (default: 20)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory to save low-confidence crops to (default: outputs/low_confidence_crops/)",
    )
    args = parser.parse_args()

    try:
        with VideoFileCapture(args.video) as capture:
            detector = VehicleDetector(args.model, args.imgsz)
            print(f"Running detection on {args.video.name} ({capture.frame_count} frames)...")
            records = collect_detections(capture, detector)
    except (FileNotFoundError, VideoOpenError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    print(f"Total detections: {len(records)}")
    print_distribution(records)

    saved = save_low_confidence_crops(args.video, records, args.crops_per_class, args.output_dir)
    print()
    print("=" * 60)
    print(f"Saved {len(saved)} low-confidence crops to {args.output_dir}/")
    print("=" * 60)


if __name__ == "__main__":
    main()
