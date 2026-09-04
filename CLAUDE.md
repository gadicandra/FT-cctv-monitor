# Instructions for Claude Code

## Source of truth

`PRD.md` in this repository is the specification. Read it before any work.
If `PRD.md` is ambiguous, incomplete, or contradicts what I ask for, say so and
ask. Do not invent a requirement and do not silently pick an interpretation.

## Current milestone

**M0.2 — vehicle detection on a local video file.**

In scope right now:
- environment and model verification
- video metadata inspection
- reading and displaying frames
- YOLO detection filtered to the four vehicle classes
- drawing bounding boxes, class labels, confidence
- an FPS readout

**Explicitly out of scope. Do not implement these, even partially, even if it
seems trivial or helpful:**
- object tracking or track IDs (that is M0.3)
- speed estimation, virtual lines, measurement zones (M0.4)
- homography or calibration (M0.4)
- FastAPI, any HTTP server, any API endpoint (M1)
- any database, ORM, or migration (M1)
- any frontend, HTML, or JavaScript (M1)
- Docker (M2)
- model training or fine-tuning — this project uses pretrained COCO weights only

If a task appears to require something from the out-of-scope list, stop and tell
me rather than building it.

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
