# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Inspect every video in datasets/videos/ for FR-13 timing correctness.

FR-13 computes elapsed time for file sources as frame_index / fps. If
OpenCV's reported FPS or frame count is wrong -- which happens with variable
frame rate (VFR) source files -- every speed estimate downstream is wrong by
a roughly constant factor, and that is invisible just by watching the
annotated output video. This script exists to catch that before any
detection or speed code is written against these files.
"""
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
VIDEOS_DIR = REPO_ROOT / "datasets" / "videos"
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}

DURATION_MISMATCH_THRESHOLD_PCT = 1.0
MIN_PLAUSIBLE_FPS = 1.0
MAX_PLAUSIBLE_FPS = 240.0


def fourcc_to_str(fourcc_float: float) -> str:
    fourcc_int = int(fourcc_float)
    if fourcc_int == 0:
        return "(none)"
    chars = "".join(chr((fourcc_int >> (8 * i)) & 0xFF) for i in range(4))
    return chars if chars.isprintable() else repr(chars)


def probe_with_ffprobe(path: Path) -> dict:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=r_frame_rate,avg_frame_rate,nb_frames,codec_name:format=duration",
        "-of", "json",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    stream = data["streams"][0] if data.get("streams") else {}
    fmt = data.get("format", {})
    return {
        "codec_name": stream.get("codec_name"),
        "r_frame_rate": stream.get("r_frame_rate"),
        "avg_frame_rate": stream.get("avg_frame_rate"),
        "nb_frames": stream.get("nb_frames"),
        "duration": float(fmt["duration"]) if "duration" in fmt else None,
    }


def parse_rate(rate_str: str | None) -> float | None:
    """Parse an ffprobe "num/den" rate string. Returns None if undefined (0/0)."""
    if not rate_str:
        return None
    try:
        value = Fraction(rate_str)
    except (ValueError, ZeroDivisionError):
        return None
    return float(value) if value.denominator != 0 else None


def inspect_one(path: Path) -> bool:
    """Print a report for one video. Returns True if it passed all checks."""
    print(f"\n{'=' * 70}")
    print(f"{path.name}")
    print("=" * 70)

    passed = True

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        print("  FAILED TO OPEN with OpenCV.")
        return False

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fourcc = fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC))
    cv_fps = cap.get(cv2.CAP_PROP_FPS)
    cv_frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    cap.release()

    print(f"  resolution:          {width}x{height}")
    print(f"  codec (FOURCC):      {fourcc}")
    print(f"  CAP_PROP_FPS:        {cv_fps}")
    print(f"  CAP_PROP_FRAME_COUNT:{cv_frame_count}")

    try:
        probe = probe_with_ffprobe(path)
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"  ffprobe FAILED: {exc}")
        return False

    ffprobe_duration = probe["duration"]
    print(f"  ffprobe duration:    {ffprobe_duration}")
    print(f"  ffprobe r_frame_rate:  {probe['r_frame_rate']}")
    print(f"  ffprobe avg_frame_rate:{probe['avg_frame_rate']}")

    # --- Check 1: FPS plausibility ---
    if cv_fps <= 0 or cv_fps != cv_fps:  # cv_fps != cv_fps catches NaN
        print(f"  \U0001F6A8 FLAG: CAP_PROP_FPS is {cv_fps} -- unusable for FR-13 timing.")
        passed = False
    elif not (MIN_PLAUSIBLE_FPS <= cv_fps <= MAX_PLAUSIBLE_FPS):
        print(
            f"  \U0001F6A8 FLAG: CAP_PROP_FPS = {cv_fps} is outside the plausible range "
            f"[{MIN_PLAUSIBLE_FPS}, {MAX_PLAUSIBLE_FPS}] for a CCTV source."
        )
        passed = False

    # --- Check 2: OpenCV duration vs ffprobe duration ---
    if cv_fps > 0 and ffprobe_duration:
        cv_duration = cv_frame_count / cv_fps
        pct_diff = abs(cv_duration - ffprobe_duration) / ffprobe_duration * 100
        print(f"  duration (frame_count/fps): {cv_duration:.3f}s")
        print(f"  duration (ffprobe):         {ffprobe_duration:.3f}s")
        print(f"  difference:                 {pct_diff:.2f}%")
        if pct_diff > DURATION_MISMATCH_THRESHOLD_PCT:
            print(
                f"  \U0001F6A8 FLAG: duration mismatch of {pct_diff:.2f}% exceeds "
                f"{DURATION_MISMATCH_THRESHOLD_PCT}% threshold. frame_count/fps does not "
                f"agree with the container's actual duration -- FR-13 timing will be wrong "
                f"by roughly this factor."
            )
            passed = False
    else:
        print("  duration comparison skipped (fps or ffprobe duration unusable).")

    # --- Check 3: VFR suspicion ---
    r_rate = parse_rate(probe["r_frame_rate"])
    avg_rate = parse_rate(probe["avg_frame_rate"])
    vfr_reasons = []
    if avg_rate is None and probe["avg_frame_rate"] is not None:
        vfr_reasons.append(f"avg_frame_rate is undefined ({probe['avg_frame_rate']})")
    if r_rate is not None and r_rate > MAX_PLAUSIBLE_FPS:
        vfr_reasons.append(
            f"r_frame_rate ({r_rate:.1f}) looks like a container timebase, not a real "
            f"frame rate -- typical of VFR WebM/Matroska files"
        )
    if r_rate is not None and avg_rate is not None and r_rate > 0:
        rate_diff_pct = abs(r_rate - avg_rate) / r_rate * 100
        if rate_diff_pct > DURATION_MISMATCH_THRESHOLD_PCT:
            vfr_reasons.append(
                f"r_frame_rate ({r_rate:.2f}) and avg_frame_rate ({avg_rate:.2f}) disagree "
                f"by {rate_diff_pct:.1f}%"
            )

    if vfr_reasons:
        print("  \U0001F6A8 FLAG: this file looks like variable frame rate (VFR):")
        for reason in vfr_reasons:
            print(f"      - {reason}")
        passed = False

    print(f"  RESULT: {'PASS' if passed else 'FAIL'}")
    return passed


def main() -> int:
    if not VIDEOS_DIR.is_dir():
        print(f"Videos directory not found: {VIDEOS_DIR}")
        return 1

    videos = sorted(
        p for p in VIDEOS_DIR.iterdir() if p.suffix.lower() in VIDEO_EXTENSIONS
    )
    if not videos:
        print(f"No video files found in {VIDEOS_DIR}")
        return 1

    results = {video.name: inspect_one(video) for video in videos}

    print(f"\n{'=' * 70}")
    print("SUMMARY")
    print("=" * 70)
    any_failed = False
    for name, ok in results.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        any_failed = any_failed or not ok

    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
