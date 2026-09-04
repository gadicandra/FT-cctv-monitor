# Instructions for Claude Code

## Source of truth

`PRD.md` in this repository is the specification. Read it before any work.
If `PRD.md` is ambiguous, incomplete, or contradicts what I ask for, say so and
ask. Do not invent a requirement and do not silently pick an interpretation.

## Current milestone

**M0.4 — calibration and line-crossing speed estimation.**

M0.3 (tracking) is done — see `docs/progress.md` for the verification
evidence and `Known issues` below for what to carry forward.

In scope right now:
- calibration: homography computed from 4 ground-plane points
- the measurement zone: entry and exit lines
- line-crossing speed estimation (FR-12)
- timing source correctness for file sources — elapsed time from frame
  index / declared FPS, not wall-clock (FR-13)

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

Carried forward from the M0.3 tracking audit (`docs/progress.md` has full
evidence). None of these block M0.4, but keep them in mind wherever M0.4
code depends on track ID continuity or class labels:

- **One confirmed fragmentation-type ID switch**, found only by manual
  visual review, not by automated per-ID heuristics: a motorcyclist tracked
  as `ID 11` (mislabeled `car`), lost, then reacquired as `ID 19` (correctly
  `motorcycle`) a few frames later, in `video1_dev.mp4`. M0.4's line-crossing
  logic (FR-12) must handle a track that never reaches the exit line
  (timeout, no record) — this is a concrete case of why that path matters,
  not a hypothetical.
- **Duplicate "ghost" tracks:** two overlapping IDs on the same physical
  rider observed simultaneously (near the motorcycle confidence floor of
  0.12).
- **44% of tracks in one full-video run lasted fewer than 5 frames** —
  mostly flicker/ghost tracks, not real vehicles. A short-lived track
  crossing the entry line but not the exit line should time out cleanly
  under FR-12, not produce a bad record.
- **Classification instability** on a handful of tracks (class flips
  between `car` and `motorcycle` while the track ID itself stays stable).
  Does not affect FR-12 (keyed on ID, not class) but would affect any
  per-class reporting.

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
