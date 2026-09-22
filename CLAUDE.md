# Instructions for Claude Code

## Source of truth

`PRD.md` in this repository is the specification. Read it before any work.
If `PRD.md` is ambiguous, incomplete, or contradicts what I ask for, say so and
ask. Do not invent a requirement and do not silently pick an interpretation.

## Current milestone

**M1.3 — Admin UI & Configuration API.**

M1.2 (Persistence) is done — SQLite database, SQLAlchemy models, and Alembic migrations are in place. The CV worker now persists speed records and processing sessions, and the API fetches from the DB.

In scope right now:
- **FR-01 (Add Camera API)**: Full CRUD REST API for cameras (`POST`, `GET`, `PUT`, `DELETE /api/cameras`).
- **FR-02 (Calibration API)**: API to save/update camera calibrations.
- **Admin UI**: A frontend application built with HTML, Vanilla CSS, and JavaScript. Needs a modern, premium design.
- The UI should include pages for managing cameras and viewing the speed records datatable.

**Explicitly out of scope. Do not implement these, even partially, even if it seems trivial or helpful:**
- Operator live view, overspeed detection/snapshots (M1.4)
- Auth and security (M1.5)
- continuous/homography-based speed estimation over a sliding window (M3)
- Docker (M2)
- indexes beyond what M1 needs (PRD §12.3 defers `speed_records` indexes until ~100k rows), `vehicle_detections`/per-frame storage (PRD §12.3, explicitly excluded from M1)
- model training or fine-tuning — this project uses pretrained COCO weights only

If a task appears to require something from the out-of-scope list, stop and tell me rather than building it.

Note: `streams.py`/`frame_buffer.py` (FR-18 live stream), `is_overspeed`,
and `snapshot_path` already exist in the codebase — built early, during
M1.1, not part of M1.3 work. Left in place (functional, covered by
passing tests) rather than stripped. See `docs/progress.md`'s "Repository
cleanup and M1.4 scope-creep note" for detail. Do not mistake this for
M1.3 scope, and do not rebuild it from scratch when M1.4 starts.

## Calibration debt

**The DTNTF calibration distance is now physically measured, but accuracy
has not been independently validated against GPS ground truth.**
`world_height_m=26.25` in `configs/cameras/dtntf.json` was measured
on-site (P1–P2 far edge to P4–P3 near edge = 26.25m, entry line to
exit line = 14.7m), replacing the previous back-solved value (12.7105m
from a stopwatch pass) and the intermediate on-site estimate (10.0m).
The homography-computed zone distance is 14.1265m, consistent with the
14.7m on-site measurement to within ~4%.

This resolves the M0.5 calibration debt's steps 1–2 (physical
measurement). What remains before deployment or any accuracy claim:

Before deployment or any accuracy claim to a customer:
1. ~~Physically measure the real-world distance~~ — **DONE** (26.25m,
   2026-09-21).
2. ~~Replace the back-solved `world_height_m`~~ — **DONE** (26.25m
   replaces 12.7105m → 10.0m → 26.25m).
3. Collect at least 10 ground-truth passes with a GPS logger, across a
   speed range and both directions (PRD §17.1's actual protocol — the
   stopwatch method used so far is the explicitly-lower-confidence
   fallback).
4. Re-run `scripts/evaluate_accuracy.py` against that independent ground
   truth before quoting any MAE/MAPE/bias figure externally.

All M0.5 accuracy metrics (MAE, MAPE, bias) were computed against the
old back-solved calibration (12.7105m) and are **no longer valid** under
the current 26.25m calibration — they must be re-run before being cited.

## Known issues

Carried forward from M0.3, M0.4, M0.5, and M1.1 (`docs/progress.md` has
full evidence for all four; `docs/accuracy_report.md` has the M0.5
accuracy detail). None of these block M1.2, but keep them in mind wherever
M1.2's persistence layer depends on track ID continuity, class labels, or
trusts the DTNTF calibration's numbers as final:

- **`POST /api/cameras/start` doesn't return HTTP 409 for an uncalibrated
  camera**, only for one that's already running — `CVWorker.start()`
  swallows a `CalibrationError` into `status: "error"` on the worker
  instead of raising, so `cameras.py` has nothing to catch (M1.1,
  `docs/progress.md` M1.1 "Issues encountered"). FR-22's acceptance text
  literally calls for 409 here. Relevant to M1.2 because persisting a
  `processing_sessions` row for a run that never actually started
  processing would misrepresent history — decide how (or whether) to
  record these before wiring session persistence into `start_camera()`.
- **The DTNTF calibration is tentative, back-solved, not physically
  measured.** See `## Calibration debt` above — this is the single most
  important carried-forward issue and has its own section for that reason.
- **Motorcycle-class MAPE (13.07%) fails the 12% accuracy gate on its own**,
  even though the M0.5 overall/blended figure (9.45%) passes (n=3
  motorcycles, n=2 cars — both far too small to generalize from). Do not
  quote the overall MAPE as "the" accuracy figure; PRD §17.3/§21 are
  explicit that a blended number is close to meaningless here and that
  motorcycles are a first-class accuracy target, not an edge case.
- **DTNTF's zone is now 14.1265m** (previously 6.8402m under the M0.5
  back-solved calibration, and 5.3816m under the intermediate 10.0m
  measurement — see `docs/progress.md` for the calibration history). The
  current zone length, under the physically measured 26.25m calibration,
  gives a worst-case timing-quantisation error of **~3.6% at 20 km/h** at
  the camera's actual 29.583333 fps — substantially lower than the ~9.5%
  figure under the previous 6.8402m zone. Still worth verifying with GPS
  ground-truth passes before quoting accuracy externally.
- **One M0.5 finding on `track 63` (`Video_DTNTF_2.mp4`) is unexplained
  beyond a plausible hypothesis:** the pipeline registered its entry-line
  crossing 16 frames later than a human's manual frame count (exit only 4
  frames early), accounting for a +4.02 km/h error on that vehicle.
  `crosses_line()`/`crosses_line_carrying_forward()` were confirmed correct
  on the real trajectory (`scripts/debug_track_crossing.py`) — not a
  crossing-logic bug. Working hypothesis: a human's holistic "vehicle
  reached the line" judgement vs. the algorithm's strict box-derived
  ground-contact-point test can disagree by double-digit frames when a
  second vehicle travels close alongside (visible in
  `outputs/debug/dtntf2_track63_frames/`), adding box jitter. Not confirmed
  against a second occurrence — check for recurrence if per-vehicle error
  outliers show up again.
- **M0.5's ground truth is small and largely internal-consistency-only**:
  n=5 manual-frame-count vehicles (Scenario C — tests whether the pipeline's
  crossing frame agrees with a human's, using the *same* unvalidated
  distance calibration on both sides, so a real distance error would not
  show up here) plus n=1 stopwatch pass (Scenario B — used to back-solve
  the calibration itself, so it cannot also validate it). PRD §17.1 calls
  for a minimum of 25 GPS-logged passes; this milestone is far below that
  floor.
- **Two confirmed fragmentation-type ID switches**, found only by manual
  visual review, not by automated per-ID heuristics: a motorcyclist tracked
  as `ID 11` (mislabeled `car`), lost, then reacquired as `ID 19` (correctly
  `motorcycle`) a few frames later, in `video1_dev.mp4` (M0.3); and `track
  76` in `Video_DTNTF_2.mp4`, lost mid-zone at frame 409 before reaching
  the exit line (M0.4). FR-12's timeout/no-record path is what handles
  this — a concrete, now twice-confirmed case, not a hypothetical.
- **Duplicate "ghost" tracks and static/parked-vehicle flicker:** M0.3
  found two overlapping IDs on the same physical rider (near the
  motorcycle confidence floor of 0.12); M0.4 found 27 of 33 tracked
  objects on `Video_DTNTF_2.mp4` were static/parked motorcycles near the
  (rejected) entry-line position, filtered by a brute-force
  `MIN_TRACK_DISPLACEMENT_PX = 100` threshold
  (`scripts/run_speed.py::find_ghost_track_ids`) rather than a principled
  model — may need per-camera tuning.
- **44% of tracks in one M0.3 full-video run lasted fewer than 5 frames**
  — mostly flicker/ghost tracks, not real vehicles. A short-lived track
  crossing the entry line but not the exit line times out cleanly under
  FR-12 (verified in M0.4), not producing a bad record.
- **Classification instability** on a handful of tracks (class flips
  between `car` and `motorcycle` while the track ID itself stays stable).
  Does not affect FR-12 (keyed on ID, not class), but did require checking
  in M0.5's per-class breakdown — `scripts/evaluate_accuracy.py` prints a
  class-mismatch warning when a matched ground-truth/pipeline pair disagree
  on class, which did not fire in the M0.5 run, but keep watching for it.
- **No `keluar` (outbound) vehicles observed** in any DTNTF clip so far —
  the exit-then-entry direction path is unit-tested but still unconfirmed
  against real traffic.

## Project conventions

- Python 3.11 or 3.12. Do not add code that requires 3.13.
- `vision/` is pure computer vision. It must never import FastAPI, SQLAlchemy,
  Flask, or anything HTTP-related. This boundary is requirement FR-23 and it is
  what makes later milestones possible.
- `scripts/` holds runnable entry points. Real logic belongs in `vision/`, not in
  a script.
- Model weights live in `models/`. Pass the path explicitly — do not rely on
  Ultralytics' default download location, which is the current working directory.
- Videos live in `datasets/videos/`. Never commit videos, weights, or snapshots.
- Vehicle classes are COCO IDs: `2 car, 3 motorcycle, 5 bus, 7 truck`. Define
  these in one place and import them; do not repeat the literals.
- Configurable values (confidence threshold, model path, inference size) go in a
  config module or CLI arguments, never hardcoded mid-function.
- Comments explain *why*, not *what*. Do not narrate obvious lines.

## Working style

- Build the smallest thing that can be verified, then stop and let me verify it.
  Do not chain several steps together in one go.
- Prefer straightforward procedural code. No abstract base classes, no plugin
  registries, no dependency-injection frameworks. This codebase is read by a
  beginner.
- When you finish a piece of work, tell me: what you changed, which `FR-xx`
  requirements it satisfies, exactly what command I should run, and what I should
  expect to see.
- If a command you ran failed, show me the actual error. Do not paraphrase it.

## Terminology

The two videos in `datasets/videos/` are **test and validation footage**, not
training data. There is no training step in this project.
