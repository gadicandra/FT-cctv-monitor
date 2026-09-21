# Accuracy report (M0.5)

Living document, per PRD §17.4. Every section below states metric values,
`n`, ground-truth method, camera/calibration identity, clip, lighting and
weather, and a per-class breakdown — an accuracy figure without those is
not a result.

**Status: METRICS BELOW ARE STALE — computed under a previous calibration
(world_height_m=12.7105, zone=6.8402m) that has been superseded.**
As of 2026-09-21, `world_height_m` is **26.25m** (physically measured
on-site), zone distance is **14.1265m**. All speed values and error
metrics in this report were produced under the old calibration and are
**no longer valid**. A fresh `evaluate_accuracy.py` run against new
ground truth is required before any accuracy claim. See "Calibration
debt" below for what remains.

## Camera and calibration identity

- Camera: `DTNTF`, config `configs/cameras/dtntf.json`
- Clip: `datasets/videos/Video_DTNTF_2.mp4` (1464×828, 29.583333 fps, read
  from the file itself, not the config — FR-13)
- Calibration quad (`image_points`): `[[415,288],[575,239],[1263,431],[684,755]]`
- Entry line: `[[453,357],[690,271]]` — independent click, not the quad's
  own far edge (see M0.5 recalibration note in `docs/progress.md`)
- Exit line: `[[1259,428],[683,752]]` — independent click, near the quad's
  own near edge but not required to be
- `world_width_m`: 6.0 (unchanged, never back-solved)
- `world_height_m`: **12.7105** at time of this report (back-solved).
  **Now superseded by 26.25m** (physically measured on-site, 2026-09-21).
- `zone_distance_m`: **6.8402** at time of this report. **Now 14.1265m**
  under the current 26.25m calibration.
- `calibration_status`: was `tentative`; now `distance measured` (physical
  measurement done, GPS ground-truth passes still needed)
- Lighting/weather: daylight, clear, based on visual inspection of the clip
  only — no lux meter or weather log was recorded. This is a gap, not a
  measured "daylight-clear" condition tag.

## Ground truth methods (two, not interchangeable)

**Scenario B — single stopwatch pass, `Video_DTNTF_Kecepatan_std.mp4`.**
One motorcycle, hand-timed over a physically walked 25 m: 5.24 s →
17.18 km/h. This measurement was then used to *back-solve*
`world_height_m` (see Calibration debt) — **it cannot also be used as an
independent accuracy validation of that same calibration.** Doing so would
be circular: the calibration was built to make this exact pass agree.
Reported here only as a transparency record, not as an evaluate_accuracy.py
input.

| | |
|---|---|
| n | 1 |
| Ground truth | 17.18 km/h (25 m / 5.24 s, stopwatch, ±0.8 km/h stated precision) |
| Pipeline (corrected calibration) | 17.2 km/h |
| Error | +0.02 km/h |

This near-zero error is **by construction**, not evidence of accuracy.

**Scenario C — manual frame counting, `Video_DTNTF_2.mp4`.** All 5
vehicles that completed the pipeline's zone in this clip, independently
re-marked frame-by-frame on the raw (no-overlay) video by a human, using
`scripts/manual_ground_truth.py`, against the *same* `zone_distance_m`
(6.8402 m) and file FPS the pipeline itself uses. This tests **pipeline
internal consistency — does the algorithm's entry/exit frame agree with a
human's frame judgment** — not absolute real-world accuracy, since both
sides share the same (unvalidated) distance calibration. A real distance
error in `world_height_m` would not show up here at all; only
frame-crossing disagreement would.

## Metrics (Scenario C, `scripts/evaluate_accuracy.py`)

Matching: ground-truth vehicle ↔ pipeline track by entry/exit frame-range
overlap (intersection/union ≥ 0.5), not track ID — the two use unrelated
numbering. All 5/5 matched (lowest overlap 0.718, vehicle 2 ↔ track 63).

**OVERALL (n=5)**

| Metric | Value |
|---|---|
| MAE | 0.9975 km/h |
| MAPE | 9.45 % |
| RMSE | 1.8278 km/h |
| Bias | +0.7419 km/h |

**Per class**

| Class | n | MAE | MAPE | RMSE | Bias |
|---|---|---|---|---|---|
| car | 2 | 0.4818 km/h | 4.01 % | 0.5068 km/h | −0.1572 km/h |
| motorcycle | 3 | 1.3412 km/h | 13.07 % | 2.3231 km/h | +1.3412 km/h |

**PRD §20 hard gate (MAE ≤ 5, MAPE ≤ 12%, bias within ±1.5 km/h):**
overall **passes** on paper (MAE 0.9975, MAPE 9.45%, bias +0.74). But the
**motorcycle class alone (MAPE 13.07%) exceeds the 12% gate** — PRD §17.3
and §21 are explicit that motorcycles are a first-class accuracy target,
not an edge case to average away, and that "a single blended accuracy
number is close to meaningless for this product." Reporting only the
overall PASS and not this per-class breakdown would violate that.

Per-vehicle detail:

| gt_id | track_id | class | manual km/h | pipeline km/h | error | overlap |
|---|---|---|---|---|---|---|
| 4 | 166 | motorcycle | 10.7130 | 10.7130 | +0.0000 | 0.971 |
| 5 | 172 | car | 12.7804 | 12.1414 | −0.6390 | 0.950 |
| 3 | 102 | car | 10.7130 | 11.0376 | +0.3246 | 0.942 |
| 1 | 42 | motorcycle | 12.5601 | 12.5601 | +0.0000 | 0.841 |
| 2 | 63 | motorcycle | 10.2603 | 14.2840 | +4.0237 | 0.718 |

### Track 63 — largest error, investigated

Manual: entry frame 340, exit frame 411 (71 frames, 2.4000 s). Pipeline:
entry frame 356, exit frame 407 (51 frames, 1.7239 s).

- Entry: pipeline **16 frames later** than manual (356 vs 340)
- Exit: pipeline **4 frames earlier** than manual (407 vs 411)
- Net: pipeline's zone traversal is 20 frames (0.68 s) shorter →
  overestimates speed by +4.02 km/h

Per the >5-frame criterion set before this investigation: the entry-line
gap alone (16 frames) exceeds it and accounts for the error. Diagnosed with
`scripts/debug_track_crossing.py` (unmodified `crosses_line`/
`crosses_line_carrying_forward`, called on the real tracked trajectory) plus
visual review of `outputs/debug/dtntf2_track63_frames/frame_0340.jpg` through
`frame_0411.jpg`:

- `crosses_line()`/`crosses_line_carrying_forward()` fired exactly once for
  each line, no double-count, no missed crossing — **not a crossing-logic
  bug**.
- At frame 340 the ground-contact point (bottom-centre of the YOLO box,
  FR-11) sits close to the entry line visually, but numerically still on
  the "not yet crossed" side; the pipeline only registers the crossing at
  frame 356, once the box's bottom edge has clearly moved past it.
- Two motorcycles travel close together through this segment (a visible
  pair/tandem), which is a plausible source of extra box jitter for track
  63 specifically, right at the entry line.
- At the exit line the two disagree by only 4 frames — within normal
  manual-counting reaction-time noise, not a structural issue.
- Working hypothesis: a human's holistic "the vehicle reached the line"
  judgment and the algorithm's strict test of one box-derived point against
  the same pixel line are not the same measurement, and can disagree by
  double digits of frames when the target is small and jittery near that
  specific line. Not confirmed against a second occurrence — n=1 for this
  specific failure mode too.

## Calibration debt

**The DTNTF calibration is currently TENTATIVE.** `world_height_m=12.7105`
was back-solved from a single stopwatch ground-truth pass (Scenario B
above), not physically measured. Every speed number in this report,
including the metrics that "pass" the hard gate above, inherits that
uncertainty — a wrong `world_height_m` rescales every reported speed by
close to the same constant factor (confirmed empirically: rescaling from
25.0m to 12.7105m moved all 5 `Video_DTNTF_2.mp4` speeds by 0.506–0.510×,
essentially one shared factor, not 5 independent corrections).

Known, stated risk factors on top of the back-solved distance:

- **Zone is short (6.8402 m).** Re-deriving PRD §8.4's timing-quantisation
  table for this zone length, this camera's real 29.583333 fps, and a
  20 km/h vehicle: elapsed time ≈ 1.23 s, worst-case frame-quantisation
  error ≈ ±33 ms / 1.23 s ≈ **9.5%** — larger than the 12% MAPE gate on its
  own, before any other error source. A short zone amplifies every other
  error in this report.
- **n=5**, all from one clip, one lighting condition, one direction
  (`masuk`) — PRD §17.1 calls for a minimum of 25 passes across a speed
  range, in both directions, GPS-preferred. This evaluation is far below
  that floor.
- **No independent distance validation exists.** Nothing in this report
  confirms `world_height_m=12.7105` (or any other value) against a
  physically measured baseline.

**Before deployment or any accuracy claim to a customer:**

1. Physically measure, with a tape or wheel, the real-world distance
   between the calibration quad's P1–P2 edge and P4–P3 edge (or whatever
   physical markers correspond to them) at the camera site.
2. Replace the back-solved `world_height_m` with that measured value.
3. Collect at least 10 ground-truth passes with a GPS logger, across a
   speed range, both directions (PRD §17.1's protocol, not the stopwatch
   fallback).
4. Re-run `evaluate_accuracy.py` against that independent ground truth
   before quoting any MAE/MAPE/bias figure externally.

## Recommendations

- Do not proceed past M0.5 as "validated" on the strength of this report
  alone — treat it as a consistency check that the pipeline's mechanics
  (matching, crossing detection, metric computation) work correctly, not
  as proof the calibration is correct.
- Investigate whether the 16-frame entry-crossing lag seen on track 63
  recurs on other tracks/videos before concluding it's an isolated case.
- Re-measure the zone physically (see Calibration debt) as the single
  highest-leverage next step — it removes the biggest open unknown in
  every number above.
