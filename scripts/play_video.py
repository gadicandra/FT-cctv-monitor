# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Read a video file frame by frame via vision.video.capture.VideoFileCapture.

Either displays frames in a window (--display, quit with 'q') or writes them
to an output video file (--output PATH). Exactly one must be chosen: this is
a display-only-if-you-have-one, write-only-if-you-don't split, since a dev
or CI machine may have no attached screen.
"""
import argparse
import sys
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.video.capture import VideoFileCapture, VideoOpenError  # noqa: E402


def run_display(capture: VideoFileCapture) -> None:
    for frame in capture.frames():
        cv2.imshow("play_video", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()


def run_write(capture: VideoFileCapture, output_path: Path) -> None:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    width, height = capture.resolution
    writer = cv2.VideoWriter(str(output_path), fourcc, capture.fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError(f"Could not open output file for writing: {output_path}")

    frame_count = 0
    try:
        for frame in capture.frames():
            writer.write(frame)
            frame_count += 1
    finally:
        writer.release()

    print(f"Wrote {frame_count} frames to {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Path to the video file")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--display", action="store_true", help="Show frames in a window")
    mode.add_argument("--output", type=Path, help="Write frames to this output video file")
    args = parser.parse_args()

    try:
        with VideoFileCapture(args.video) as capture:
            width, height = capture.resolution
            print(
                f"{args.video.name}: {width}x{height} @ {capture.fps:.2f} fps, "
                f"{capture.frame_count} frames"
            )
            if args.display:
                run_display(capture)
            else:
                run_write(capture, args.output)
    except (FileNotFoundError, VideoOpenError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
