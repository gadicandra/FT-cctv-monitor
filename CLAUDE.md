# Instructions for Claude Code

## Source of truth

`PRD.md` in this repository is the specification. Read it before any work.
If `PRD.md` is ambiguous, incomplete, or contradicts what I ask for, say so and
ask. Do not invent a requirement and do not silently pick an interpretation.

## Current milestone

**M0.5 — accuracy v1 (validated numbers, PRD §17 / §20 hard gate).**

M0.4 (calibration and line-crossing speed estimation) is done — see
`docs/progress.md` for the verification evidence and `Known issues` below
for what to carry forward.

In scope right now:
- ground-truth collection: GPS or stopwatch method, recorded per vehicle
  pass
- run the speed pipeline (`scripts/run_speed.py`) on the holdout video,
  `Video_DTNTF_3_std.mp4` — not the dev video used for all M0.4 tuning
- accuracy metrics: MAE, MAPE, RMSE, bias
- per-class breakdown (car vs. motorcycle)
- `scripts/evaluate_accuracy.py`

**Hard gate — no web work (M1) until this passes:** MAE ≤ 5 km/h, MAPE ≤
12%, bias within ±1.5 km/h (PRD §20).

**Explicitly out of scope. Do not implement these, even partially, even if it
seems trivial or helpful:**
- continuous/homography-based speed estimation over a sliding window (M3)
- FastAPI, any HTTP server, any API endpoint (M1)
- any database, ORM, or migration (M1)
- any frontend, HTML, or JavaScript (M1)
- Docker (M2)
- model training or fine-tuning — this project uses pretrained COCO weights only

If a task appears to require something from the out-of-scope list, stop and tell
me rather than building it.

## Known issues

Carried forward from M0.3 and M0.4 (`docs/progress.md` has full evidence
for both). None of these block M0.5, but keep them in mind wherever M0.5
code depends on track ID continuity, class labels, or trusts the DTNTF
calibration as-is:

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
  Does not affect FR-12 (keyed on ID, not class) but would affect
  M0.5's per-class accuracy breakdown if a vehicle's class flips between
  its ground-truth pass and its recorded `vehicle_class`.
- **DTNTF calibration's zone is short (12.9784m)** vs. PRD §8.4's
  recommended 20-30m, because of a detector blind spot at the far end of
  this camera's FOV — not because of a bad calibration click. Worst-case
  timing error at this zone length and the camera's actual 29.583333 fps
  is ~2.9% at 40 km/h (see `docs/progress.md` M0.4 section for the
  derivation) — factor this in when interpreting M0.5's MAE/MAPE against
  the hard gate; a longer zone would tighten this if the metrics come in
  close to the gate.
- **No `keluar` (outbound) vehicles observed** in the M0.4 dev clip — the
  exit-then-entry direction path is unit-tested but unconfirmed against
  real traffic. Check whether the holdout clip has outbound traffic before
  assuming ground-truth collection only needs to cover one direction.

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
