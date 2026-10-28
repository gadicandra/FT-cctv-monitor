# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Accuracy evaluation against ground truth (PRD Section 17, M0.5).

Matches ground-truth vehicles (scripts/manual_ground_truth.py output) to
pipeline speed records (scripts/run_speed.py output) by ENTRY/EXIT FRAME
RANGE OVERLAP, not track_id -- the two use unrelated numbering schemes:
ground truth uses vehicle_id 1..n in the order a human counted them,
pipeline uses ByteTrack's own track_id, assigned across the whole video.
A ground-truth vehicle is matched to whichever pipeline track's
[entry_frame, exit_frame] interval overlaps it most, using intersection /
union of the two intervals, provided that fraction clears
--overlap-threshold (default 0.5).

Reports MAE, MAPE, RMSE, and bias (Section 17.2), in the format Section
17.4 requires: metric values, n, ground-truth method, camera/calibration
identity, clip, and a per-class breakdown. An accuracy figure without
those is not a result, per that section.
"""
import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))  # so `import vision` works when run directly

from vision.calibration.homography import compute_homography, compute_zone_distance  # noqa: E402
DEFAULT_GROUND_TRUTH_CSV = REPO_ROOT / "outputs" / "speed_records" / "dtntf_ground_truth.csv"
DEFAULT_PIPELINE_CSV = REPO_ROOT / "outputs" / "speed_records" / "dtntf_speeds.csv"
DEFAULT_CONFIG_PATH = REPO_ROOT / "configs" / "cameras" / "dtntf.json"

DEFAULT_MIN_OVERLAP_FRACTION = 0.5  # intersection / union of [entry_frame, exit_frame] intervals


def read_csv_rows(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def frame_range(entry_frame: str, exit_frame: str) -> tuple[int, int]:
    entry, exit_ = int(entry_frame), int(exit_frame)
    return (entry, exit_) if entry <= exit_ else (exit_, entry)


def overlap_fraction(range_a: tuple[int, int], range_b: tuple[int, int]) -> float:
    a_start, a_end = range_a
    b_start, b_end = range_b
    intersection = max(0, min(a_end, b_end) - max(a_start, b_start))
    union = max(a_end, b_end) - min(a_start, b_start)
    return intersection / union if union > 0 else 0.0


def match_ground_truth_to_pipeline(
    ground_truth_rows: list[dict], pipeline_rows: list[dict], min_overlap_fraction: float
) -> tuple[list[dict], list[dict], list[dict]]:
    """Greedy best-overlap matching (n is small here, so greedy-by-highest-
    overlap is exact enough -- no need for a full assignment solver).

    Returns (matches, unmatched_ground_truth, unmatched_pipeline). Each
    match is {"ground_truth": row, "pipeline": row, "overlap_fraction": float}.
    """
    candidates = []
    for gt_row in ground_truth_rows:
        gt_range = frame_range(gt_row["entry_frame"], gt_row["exit_frame"])
        for pipe_row in pipeline_rows:
            pipe_range = frame_range(pipe_row["entry_frame"], pipe_row["exit_frame"])
            overlap = overlap_fraction(gt_range, pipe_range)
            if overlap >= min_overlap_fraction:
                candidates.append((overlap, gt_row, pipe_row))

    candidates.sort(key=lambda c: c[0], reverse=True)
    matched_gt_ids: set[str] = set()
    matched_pipe_ids: set[str] = set()
    matches = []
    for overlap, gt_row, pipe_row in candidates:
        gt_id = gt_row["vehicle_id"]
        pipe_id = pipe_row["track_id"]
        if gt_id in matched_gt_ids or pipe_id in matched_pipe_ids:
            continue  # each ground-truth vehicle and each pipeline track is used at most once
        matched_gt_ids.add(gt_id)
        matched_pipe_ids.add(pipe_id)
        matches.append({"ground_truth": gt_row, "pipeline": pipe_row, "overlap_fraction": overlap})

    unmatched_gt = [r for r in ground_truth_rows if r["vehicle_id"] not in matched_gt_ids]
    unmatched_pipe = [r for r in pipeline_rows if r["track_id"] not in matched_pipe_ids]
    return matches, unmatched_gt, unmatched_pipe


def compute_metrics(errors: list[float], truth_speeds: list[float]) -> dict:
    """MAE, MAPE, RMSE, bias (PRD Section 17.2). errors[i] = predicted[i] - truth[i]."""
    n = len(errors)
    mae = statistics.mean(abs(e) for e in errors)
    mape = statistics.mean(abs(e) / t * 100 for e, t in zip(errors, truth_speeds))
    rmse = statistics.mean(e ** 2 for e in errors) ** 0.5
    bias = statistics.mean(errors)
    return {"n": n, "mae": mae, "mape": mape, "rmse": rmse, "bias": bias}


def print_metrics_block(title: str, metrics: dict) -> None:
    print(f"{title} (n={metrics['n']})")
    print(f"  MAE:  {metrics['mae']:.4f} km/h")
    print(f"  MAPE: {metrics['mape']:.2f} %")
    print(f"  RMSE: {metrics['rmse']:.4f} km/h")
    print(f"  Bias: {metrics['bias']:+.4f} km/h")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ground-truth", type=Path, default=DEFAULT_GROUND_TRUTH_CSV, help="Ground-truth CSV (manual_ground_truth.py output)")
    parser.add_argument("--pipeline", type=Path, default=DEFAULT_PIPELINE_CSV, help="Pipeline speed-records CSV (run_speed.py output)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="Camera config JSON, for reporting calibration identity")
    parser.add_argument("--overlap-threshold", type=float, default=DEFAULT_MIN_OVERLAP_FRACTION, help="Minimum entry/exit frame-range IoU to accept a match")
    args = parser.parse_args()

    try:
        ground_truth_rows = read_csv_rows(args.ground_truth)
        pipeline_rows = read_csv_rows(args.pipeline)
    except FileNotFoundError as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    config = json.loads(args.config.read_text())
    calibration = config["calibration"]

    # manual_ground_truth.py bakes manual_speed_kmh into the CSV using
    # whatever zone_distance_m was active THE DAY IT WAS RUN. If the
    # calibration is later corrected (as it was on 2026-09-17 -- see
    # CLAUDE.md's "Calibration debt"), that stored number goes stale and
    # silently compares the new pipeline against an old, wrong distance.
    # Recomputing manual_speed_kmh here from the ground truth's own
    # elapsed_seconds (calibration-independent -- just frame counts and
    # fps) and THIS run's zone_distance_m keeps both sides on the same
    # distance, always.
    homography, _ = compute_homography(
        [tuple(p) for p in calibration["image_points"]],
        calibration["world_width_m"], calibration["world_height_m"],
    )
    zone_distance_m = compute_zone_distance(
        (tuple(calibration["entry_line"][0]), tuple(calibration["entry_line"][1])),
        (tuple(calibration["exit_line"][0]), tuple(calibration["exit_line"][1])),
        homography,
    )
    for gt_row in ground_truth_rows:
        elapsed_seconds = float(gt_row["elapsed_seconds"])
        gt_row["manual_speed_kmh"] = f"{(zone_distance_m / elapsed_seconds) * 3.6:.4f}"

    print("=" * 70)
    print("ACCURACY EVALUATION (PRD Section 17)")
    print("=" * 70)
    print(f"camera:              {config['camera_name']}")
    print(f"clip (pipeline):     {config['source_videos']}")
    print(f"ground truth file:   {args.ground_truth}")
    print(f"pipeline file:       {args.pipeline}")
    print(f"zone geometry:       entry_line={calibration['entry_line']}  exit_line={calibration['exit_line']}")
    print(f"world_height_m:      {calibration['world_height_m']}")
    print(f"zone_distance_m:     {zone_distance_m:.4f} (ground truth's manual_speed_kmh recomputed against this)")
    print(f"calibration_status:  {calibration.get('calibration_status', '(not set)')}")
    print(f"calibration_method:  {calibration.get('calibration_method', '(not set)')}")
    print()

    matches, unmatched_gt, unmatched_pipe = match_ground_truth_to_pipeline(
        ground_truth_rows, pipeline_rows, args.overlap_threshold
    )

    print(f"Matched {len(matches)} / {len(ground_truth_rows)} ground-truth vehicle(s) "
          f"to pipeline tracks (overlap threshold {args.overlap_threshold}).")
    if unmatched_gt:
        print(f"  UNMATCHED ground truth: {[r['vehicle_id'] for r in unmatched_gt]}")
    if unmatched_pipe:
        print(f"  UNMATCHED pipeline tracks: {[r['track_id'] for r in unmatched_pipe]}")
    print()

    print(f"{'gt_id':>6} {'track_id':>9} {'gt_class':>11} {'pipe_class':>11} "
          f"{'manual_kmh':>11} {'pipe_kmh':>9} {'error':>8} {'overlap':>8}")
    print("-" * 70)
    errors = []
    truth_speeds = []
    per_class: dict[str, list[float]] = {}
    per_class_truth: dict[str, list[float]] = {}
    class_mismatches = []
    for match in matches:
        gt, pipe = match["ground_truth"], match["pipeline"]
        manual_speed = float(gt["manual_speed_kmh"])
        pipe_speed = float(pipe["speed_kmh"])
        error = pipe_speed - manual_speed
        errors.append(error)
        truth_speeds.append(manual_speed)

        gt_class = gt["vehicle_class"]
        per_class.setdefault(gt_class, []).append(error)
        per_class_truth.setdefault(gt_class, []).append(manual_speed)
        if gt_class != pipe["vehicle_class"]:
            class_mismatches.append((gt["vehicle_id"], gt_class, pipe["vehicle_class"]))

        print(f"{gt['vehicle_id']:>6} {pipe['track_id']:>9} {gt_class:>11} {pipe['vehicle_class']:>11} "
              f"{manual_speed:>11.4f} {pipe_speed:>9.4f} {error:>+8.4f} {match['overlap_fraction']:>8.3f}")

    print()
    if class_mismatches:
        print("Class mismatches (ground truth vs pipeline, same matched vehicle):")
        for vehicle_id, gt_class, pipe_class in class_mismatches:
            print(f"  vehicle {vehicle_id}: ground truth={gt_class}  pipeline={pipe_class}")
        print()

    if not errors:
        print("No matched pairs -- cannot compute metrics.")
        sys.exit(1)

    overall = compute_metrics(errors, truth_speeds)
    print_metrics_block("OVERALL", overall)
    print()

    for vehicle_class in sorted(per_class):
        class_metrics = compute_metrics(per_class[vehicle_class], per_class_truth[vehicle_class])
        print_metrics_block(f"CLASS: {vehicle_class}", class_metrics)
        print()

    print("Hard gate (PRD Section 20, M0.5): MAE <= 5 km/h, MAPE <= 12%, bias within +/-1.5 km/h")
    gate_pass = overall["mae"] <= 5.0 and overall["mape"] <= 12.0 and abs(overall["bias"]) <= 1.5
    print(f"Gate result on this evaluation: {'PASS' if gate_pass else 'FAIL'}")


if __name__ == "__main__":
    main()
