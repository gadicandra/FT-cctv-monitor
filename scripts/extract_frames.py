# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Save representative frames from a video to outputs/frames/ for visual review.

Used to sanity-check footage (camera stability, angle, road geometry) before
any detection or calibration work is built on top of it.
"""
import argparse
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "outputs" / "frames"


def default_indices(frame_count: int) -> list[int]:
    last = frame_count - 1
    return sorted({0, last // 2, last})


def extract(video_path: Path, indices: list[int], output_dir: Path) -> None:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open {video_path}")

    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if indices is None:
        indices = default_indices(frame_count)

    video_output_dir = output_dir / video_path.stem
    video_output_dir.mkdir(parents=True, exist_ok=True)

    for idx in indices:
        if not (0 <= idx < frame_count):
            print(f"  SKIPPED index {idx}: out of range (frame_count={frame_count})")
            continue

        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            print(f"  FAILED to read frame {idx}")
            continue

        out_path = video_output_dir / f"frame_{idx:06d}.jpg"
        cv2.imwrite(str(out_path), frame)
        print(f"  saved {out_path}")

    cap.release()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Path to the video file")
    parser.add_argument(
        "--indices",
        type=int,
        nargs="+",
        default=None,
        help="Frame indices to extract (default: first, middle, last)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Base output directory (default: {DEFAULT_OUTPUT_DIR})",
    )
    args = parser.parse_args()

    print(f"{args.video.name}:")
    extract(args.video, args.indices, args.output_dir)


if __name__ == "__main__":
    main()
