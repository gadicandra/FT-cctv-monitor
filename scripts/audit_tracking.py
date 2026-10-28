# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""M0.3 hard-gate audit: run tracking over a full video and report per-track
statistics plus heuristic flags for likely ID switches.

This is a report-only tool. It does not fix anything -- it narrows down
which frames to look at by eye, out of hundreds, before deciding whether
tracking is stable enough to leave M0.3 (PRD Section 20, "Hard gate -- do
not proceed on unstable IDs").

The three flags below are heuristics, not proof of a switch -- each flagged
frame still needs a visual check, same as the earlier test_tracking.py
findings.
"""
import argparse
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.config import DEFAULT_INFERENCE_SIZE  # noqa: E402
from vision.tracking.tracker import VehicleTracker  # noqa: E402
from vision.video.capture import VideoFileCapture, VideoOpenError  # noqa: E402

DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "yolo11n.pt"
DEFAULT_VIDEO_PATH = REPO_ROOT / "datasets" / "videos" / "video1_dev.mp4"

# A box that grows or shrinks by more than this fraction from one appearance
# of an ID to the next is a bigger jump than a real vehicle's perspective
# growth typically produces frame-to-frame -- more consistent with the ID
# having attached to a different, differently-sized object.
AREA_CHANGE_THRESHOLD = 0.60

# A ground-contact point that jumps more than this fraction of the frame's
# width between two appearances of the same ID is more consistent with a
# swap to a different vehicle's position than with continuous motion.
GCP_JUMP_FRACTION = 0.20


@dataclass
class TrackObservation:
    frame_index: int
    class_name: str
    box: tuple[int, int, int, int]
    ground_contact_point: tuple[int, int]


def box_area(box: tuple[int, int, int, int]) -> float:
    x1, y1, x2, y2 = box
    return max(0, x2 - x1) * max(0, y2 - y1)


def collect_observations(capture: VideoFileCapture, tracker: VehicleTracker) -> dict[int, list[TrackObservation]]:
    observations: dict[int, list[TrackObservation]] = defaultdict(list)
    for frame_index, frame in enumerate(capture.frames()):
        for vehicle in tracker.track(frame):
            observations[vehicle.track_id].append(
                TrackObservation(
                    frame_index=frame_index,
                    class_name=vehicle.class_name,
                    box=vehicle.box,
                    ground_contact_point=vehicle.ground_contact_point,
                )
            )
    return observations


def summarize_track(track_id: int, obs: list[TrackObservation]) -> dict:
    first_frame = obs[0].frame_index
    last_frame = obs[-1].frame_index
    span = last_frame - first_frame + 1
    frames_present = len(obs)
    gap_frames = span - frames_present
    classes_seen = sorted({o.class_name for o in obs})
    avg_area = sum(box_area(o.box) for o in obs) / frames_present
    return {
        "track_id": track_id,
        "first_frame": first_frame,
        "last_frame": last_frame,
        "frames_present": frames_present,
        "gap_frames": gap_frames,
        "classes_seen": classes_seen,
        "avg_area": avg_area,
    }


def find_flags(track_id: int, obs: list[TrackObservation], frame_width: int) -> list[str]:
    flags = []
    for prev, curr in zip(obs, obs[1:]):
        prev_area = box_area(prev.box)
        curr_area = box_area(curr.box)
        if prev_area > 0:
            area_change = abs(curr_area - prev_area) / prev_area
            if area_change > AREA_CHANGE_THRESHOLD:
                flags.append(
                    f"ID {track_id}: frame {prev.frame_index} -> {curr.frame_index}: "
                    f"box area changed {area_change:.0%} ({prev_area:.0f}px^2 -> {curr_area:.0f}px^2)"
                )

        dx = curr.ground_contact_point[0] - prev.ground_contact_point[0]
        dy = curr.ground_contact_point[1] - prev.ground_contact_point[1]
        jump_distance = math.hypot(dx, dy)
        jump_fraction = jump_distance / frame_width
        if jump_fraction > GCP_JUMP_FRACTION:
            flags.append(
                f"ID {track_id}: frame {prev.frame_index} -> {curr.frame_index}: "
                f"ground-contact point jumped {jump_fraction:.0%} of frame width ({jump_distance:.0f}px)"
            )

        if curr.class_name != prev.class_name:
            flags.append(
                f"ID {track_id}: frame {prev.frame_index} -> {curr.frame_index}: "
                f"class changed '{prev.class_name}' -> '{curr.class_name}'"
            )
    return flags


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, nargs="?", default=DEFAULT_VIDEO_PATH, help="Path to the video file")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Path to YOLO weights")
    parser.add_argument("--imgsz", type=int, default=DEFAULT_INFERENCE_SIZE, help="Inference image size")
    args = parser.parse_args()

    try:
        with VideoFileCapture(args.video) as capture:
            frame_width, _ = capture.resolution
            tracker = VehicleTracker(args.model, args.imgsz)
            observations = collect_observations(capture, tracker)
    except (FileNotFoundError, VideoOpenError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    summaries = [summarize_track(track_id, obs) for track_id, obs in sorted(observations.items())]

    all_flags: list[str] = []
    flagged_track_ids: set[int] = set()
    for track_id, obs in sorted(observations.items()):
        track_flags = find_flags(track_id, obs, frame_width)
        if track_flags:
            all_flags.extend(track_flags)
            flagged_track_ids.add(track_id)

    print("=" * 70)
    print("TRACKING AUDIT REPORT")
    print("=" * 70)
    print(f"video:              {args.video.name}")
    print(f"total unique tracks: {len(summaries)}")
    print()

    print("--- Per-track summary ---")
    header = f"{'ID':>5} {'first':>6} {'last':>6} {'frames':>7} {'gaps':>5}  {'classes':<20} {'avg_area':>10}"
    print(header)
    print("-" * len(header))
    for s in summaries:
        classes_label = ",".join(s["classes_seen"])
        if len(s["classes_seen"]) > 1:
            classes_label += "  <-- CLASS CHANGED"
        print(
            f"{s['track_id']:>5} {s['first_frame']:>6} {s['last_frame']:>6} "
            f"{s['frames_present']:>7} {s['gap_frames']:>5}  {classes_label:<20} {s['avg_area']:>10.0f}"
        )

    print()
    print("--- Suspicious flags (heuristics -- verify visually) ---")
    if all_flags:
        for flag in all_flags:
            print(f"  {flag}")
    else:
        print("  (none)")

    print()
    print("=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"total unique tracks:   {len(summaries)}")
    print(f"tracks flagged:        {len(flagged_track_ids)} -> {sorted(flagged_track_ids)}")
    print(f"total flags raised:    {len(all_flags)}")


if __name__ == "__main__":
    main()
