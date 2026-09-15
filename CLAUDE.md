# Instructions for Claude Code

## Source of truth

`PRD.md` in this repository is the specification. Read it before any work.
If `PRD.md` is ambiguous, incomplete, or contradicts what I ask for, say so and
ask. Do not invent a requirement and do not silently pick an interpretation.

## Current milestone

**M1.2 — Persistence (Section 12 data model).**

M1.1 (worker + API) is done — see `docs/progress.md` M1.1 section. Both
PRD §20 hard-gate tests pass (`test_boundaries.py`, and 20 start/stop
cycles with flat thread/fd counts), verified end to end through `/docs`
and a live MJPEG stream. One gap found during verification, not fixed
yet: `POST /api/cameras/start` never returns HTTP 409 for an uncalibrated
camera (only for already-running) — see `docs/progress.md` M1.1 "Issues
encountered". Everything the API and worker produce is still in-memory
only; a server restart loses it, which is exactly what M1.2 exists to fix.

In scope right now (PRD §12.1 M1 schema, SQLite):
- SQLAlchemy models for `cameras`, `calibrations`, `processing_sessions`,
  `speed_records` (skip `users` — auth is M1.5, FR-25). Write no raw SQL —
  PRD §12.3 calls this out specifically so a future Postgres move is a
  connection-string change, not a rewrite.
- Alembic migrations, applied clean from scratch.
- `calibrations` is **versioned, not mutated** (`version`, `is_active`) —
  historical speed records must stay traceable to the exact calibration
  that produced them (PRD §12.1's "what calibration produced this
  number?" requirement).
- `speed_records` denormalises `zone_distance_m` and
  `applied_speed_limit_kmh` onto the row deliberately, so later config
  changes can't retroactively alter history (FR-15). Don't normalise this
  away.
- `worker_manager.py`/`worker.py` start persisting sessions and records
  instead of (or in addition to, during transition) holding them in
  memory — this is the FR-22/FR-23 boundary's first real test under a new
  kind of change; the DB access still must not cross into `vision/`, and
  `backend/app/api/` still must not import `vision/` (`tests/test_boundaries.py`
  keeps enforcing this).
- `track_id` is only unique within a `processing_sessions` row, never
  globally — do not build anything that treats it as a cross-run vehicle
  identity (PRD §12.1 note).

**Explicitly out of scope. Do not implement these, even partially, even if it
seems trivial or helpful:**
- calibration API/wizard, live view, records table UI, auth, overspeed
  detection/snapshots (M1.3–M1.5)
- continuous/homography-based speed estimation over a sliding window (M3)
- Docker (M2)
- indexes beyond what M1 needs (PRD §12.3 defers `speed_records` indexes
  until ~100k rows), `vehicle_detections`/per-frame storage (PRD §12.3,
  explicitly excluded from M1)
- model training or fine-tuning — this project uses pretrained COCO weights only

If a task appears to require something from the out-of-scope list, stop and tell
me rather than building it.

## Calibration debt

**The DTNTF calibration is currently TENTATIVE, not physically validated.**
`world_height_m=12.7105` in `configs/cameras/dtntf.json` was back-solved
from a single stopwatch ground-truth pass (25m/5.24s = 17.18 km/h on
`Video_DTNTF_Kecepatan_std.mp4`), not measured with a tape or wheel at the
camera site. Every speed number this calibration has ever produced —
including the M0.5 accuracy metrics above — must be treated as
approximate. This is recorded in the config itself
(`calibration_status`/`calibration_method`/`calibration_notes` fields) so
it is never silently mistaken for a real calibration.

Before deployment or any accuracy claim to a customer:
1. Physically measure, with a tape or wheel, the real-world distance
   between the calibration quad's P1–P2 edge and P4–P3 edge (or whatever
   physical markers correspond to them) at the camera site.
2. Replace the back-solved `world_height_m` with that measured value.
3. Collect at least 10 ground-truth passes with a GPS logger, across a
   speed range and both directions (PRD §17.1's actual protocol — the
   stopwatch method used so far is the explicitly-lower-confidence
   fallback).
4. Re-run `scripts/evaluate_accuracy.py` against that independent ground
   truth before quoting any MAE/MAPE/bias figure externally.

Do not treat a future clean `evaluate_accuracy.py` run as closing this out
unless steps 1–2 above have actually happened — a bigger ground-truth
sample run against the same back-solved distance would still be circular.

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
- **DTNTF's zone is now 6.8402m** (was 12.9784m in M0.4, before entry/exit
  lines were decoupled from the calibration quad — see `docs/progress.md`
  M0.5 section for why). Re-derived worst-case timing-quantisation error at
  this zone length and the camera's actual 29.583333 fps is **~9.5% at
  20 km/h** — larger than the 12% MAPE gate on its own, before any other
  error source. A longer zone (or a higher-confidence detector at greater
  range) is the highest-leverage fix if MAPE needs to come down.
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
