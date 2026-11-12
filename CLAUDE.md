# Instructions for Claude Code

## Source of truth

`PRD.md` in this repository is the specification. Read it before any work.
If `PRD.md` is ambiguous, incomplete, or contradicts what I ask for, say so and
ask. Do not invent a requirement and do not silently pick an interpretation.

## Current milestone

**M1.6 — RTSP integration (real camera). Core FR-02/FR-24 mechanics are
done, and the camera now has a real, physically-measured calibration
(done by the person through the wizard, 2026-09-30) -- GPS-validated
accuracy is still the open item, same as the file-based DTNTF
calibration (see "Calibration debt" below).**

The person got a real RTSP URL for the DTNTF camera (UniFi Protect,
campus-network-only) and confirmed connectivity. Built, in the agreed
order, and verified live against that real camera (docs/progress.md's
M1.6 section has the full detail, including an important finding: UniFi
Protect's RTSPS does not send a distinguishable auth-failure signal, so a
wrong credential is reported as `timeout`, not `auth_failed`):
1. FR-05 reference-frame capture extended to RTSP sources.
2. FR-02 test-connection endpoint (`ffprobe`-based, not `cv2` directly).
3. FR-24 full `CVWorker` integration: unified read loop, reconnect with
   backoff on stream loss, complete tracker/speed-estimator state reset
   on recovery, `stop()` interruptible mid-reconnect.

Live-smoked for 18+ seconds through the real camera (placeholder
calibration, just to satisfy FR-06's check -- not a real calibration):
clean run, ~30 FPS processing against the 24fps source, clean `stop()`.
**Not verified**: the reconnect path against a real outage (only against
mocks -- deliberately forcing the shared camera or this machine offline
to test it live was judged too risky/disruptive).

**This camera (1280x720) now has a real calibration**, done by the person
through the wizard on 2026-09-30 (world_width_m=6.0, world_height_m=26.25
-- the same physically-measured values as the file-based DTNTF
calibration, re-clicked at this camera's own 1280x720 resolution).
`zone_distance_m` came out to ~14.35m, close to the 14.7m entry-exit
distance measured on-site (~2.4% off, consistent with normal re-click
precision). The person watched it run live and judged the speeds
reasonable. Two real bugs were found and fixed while doing this --
see "Known issues" below (calibration wizard's width/height labels were
swapped-in-practice-confusing; a saved calibration didn't flip the
camera's status to "calibrated"). Still not GPS-validated -- see
"Calibration debt".

### M1.6 addendum: pilot-readiness auth (not a PRD milestone number)

The person wants an internal single-camera pilot next, not a full
commercial deployment. Scoped that down explicitly with them rather than
assuming: **every API endpoint except `POST /api/auth/login` and
`GET /api/health` now requires a logged-in session** -- this is FR-25
applied broadly (every endpoint, one role: "logged in"), *not* FR-26
(role-based authorization, still M2 -- there is still only one kind of
account). Done via `dependencies=[Depends(get_current_user)]` at the
router level (`cameras.py`, `streams.py`, `records.py`,
`calibrations.py`, `settings.py`) rather than annotating every endpoint
individually, specifically so a newly-added endpoint can't accidentally
ship ungated the way `test-connection` almost did.

Also: CORS no longer defaults to `allow_origins=["*"]`
(`CORS_ALLOWED_ORIGINS` env var, empty by default -- fine for the normal
same-origin-frontend case). `docs/pilot_deployment_guide.md` is new:
reverse-proxy/HTTPS setup (Caddy, two options depending on whether a real
hostname exists), the env vars an operator needs to set, first-run setup,
and the retention cron entry -- plus an explicit list of what's still
*not* done before calling this "production" (GPS-validated accuracy chief
among them).

All integration tests that hit the API now log in first via the new
`tests/auth_helpers.py` (`create_test_user()`/`login()`/`delete_test_user()`)
-- reuse that rather than reimplementing per-test login boilerplate.

M1.5 (Auth, overspeed, snapshots) is done:
- **FR-25 (Admin login)**: `users`/`user_sessions` tables, Argon2id
  password hashing (`argon2-cffi`), session-cookie auth
  (`GET/POST /api/auth/*`), `scripts/create_admin.py` as the only way to
  create an account (no signup endpoint, no default account in the repo).
- **FR-16 (Snapshot capture)**: on an overspeed record, `worker.py` saves
  a JPEG of the fully-annotated frame via
  `backend/app/services/snapshot_service.py`, outside the repository and
  outside the web root (`SNAPSHOT_STORAGE_DIR`, env-configurable). Storage
  failure is caught and logged, never blocks the speed record write.
  Served only through `GET /api/speed-records/{id}/snapshot`, gated by
  `get_current_user`.
- **FR-17 (Retention)**: `retention_settings` table (admin-editable via
  `GET/PUT /api/settings` and `frontend/settings.html`, defaults 30/365
  days), `scripts/run_retention_cleanup.py` does the actual deletion.
  **Not self-scheduling** — needs an external cron entry to actually run
  periodically; that cron entry itself is a deployment step, not code.
- FR-15 (overspeed flagging) has existed since M1.1.

M1.4's one open item can now actually be attempted: **PRD §20's "latency
does not grow over 30 minutes"** was deferred pending a genuinely
continuous source, which this camera now is — not yet done in this
session, still open.

Remaining in scope for M1.6:
- ~~Real calibration for this camera, done deliberately by a person
  through the wizard (not by Claude)~~ -- **DONE** 2026-09-30 (see above).
- The FR-18 30-minute latency check, now unblocked.
- Optionally: verifying the reconnect path against a real outage, if a
  safe way to do that without disrupting the shared camera/network comes
  up.

Also done this session, not previously planned: an Admin UI visual
redesign (left sidebar nav with a mobile hamburger drawer, replacing the
old top navbar; a strict black/white/yellow/dark-navy-blue color system
replacing the earlier ad-hoc palette; dark/light theme toggle; a
Fullscreen control on the Live View and Calibrate video panels, done via
a CSS class rather than the Fullscreen API alone because that API doesn't
work on a plain `<div>` in every browser); and a speed-limit quick-edit
on the Cameras page (`PUT /api/cameras/{id}` already supported this --
the UI control was the only thing missing). See `docs/progress.md`.

### Since the M1.6 calibration (2026-10-07 to 2026-11-02)

Full detail in `docs/progress.md`. Summary, so nobody has to rediscover it:
- **Speed Records page** now has speed-range filters, a snapshot ZIP
  download, an Excel export (`/api/speed-records/export.xlsx`, stdlib
  writer, no new dependency) and a delete button that follows the active
  filters (no filter = deletes everything, with a count in the confirm
  dialog). Records now carry `entry_timestamp`/`exit_timestamp` (UTC, from
  the server clock); records older than 2026-10-13 have none.
- **Operations**: SQLite runs in WAL mode; `SMART_CCTV_DB_PATH` moves the
  database; `scripts/backup_database.py` needs its own cron entry.
- **Tracker** is tuned via `configs/tracker/bytetrack.yaml` and
  `NMS_IOU_THRESHOLD` (measured on test clips only, not yet on the live
  camera). Processing FPS must stay at or above the camera's FPS -- do not
  raise `imgsz`/model size on CPU-only hardware.
- **Timeout WARNINGs** say when a track was first detected past the entry
  line; the remedy for those is redrawing the entry line closer to the
  camera, a decision for the person, not a tracker change.
- **UI palette** is now navy `#01416B` / yellow `#FDD402` / grey `#D9D9D9` /
  white with black text, light theme by default (this supersedes the
  earlier "black/white/yellow/dark-navy, dark by default" description
  above). `frontend/css/style.css` holds the tokens.
- **Copyright**: `LICENSE`, `THIRD_PARTY_NOTICES.md`, and a header line in
  every source file. New source files should carry the same header
  (`Hak Cipta (c) 2026 ZaiskyDNA ... Lihat LICENSE.`). Registration
  decisions are tracked in `docs/hak_cipta/panduan_pendaftaran.md`.

### Helmet violations (PRD v2.1 §6.9, FR-27-FR-30) -- added 2026-11-03

A second analytic for **portal cameras**, sibling of the speed pipeline,
added on `feature/helmet-violations`. It deliberately shares nothing
stateful with the speed side:

```
api/helmet.py -> services/helmet_worker_manager.py -> services/helmet_worker.py -> vision/helmet/
```

- `vision/helmet/` -- `zones.py` (lane polygons, frame-size check),
  `associate.py` (head -> rider -> motorcycle incl. passengers, ported 1:1
  from the SHE project and verified identical on 639 annotated frames),
  `detector.py` (track, per-rider vote, one violation per track). Pure CV,
  FR-23 still holds (`tests/test_boundaries.py`).
- Own tables `helmet_sessions` / `helmet_violations` (migration
  `b309d8f4e8a7`), own worker slot on `app.state.helmet_worker_manager` --
  a helmet camera and the speed camera run at the same time.
- `cameras.helmet_portal` (`MSK` | `KEL` | NULL) marks a helmet camera.
  Helmet cameras have no calibration; FR-05-FR-08 do not apply. Start
  returns 409 if the source isn't the zone file's 3840x2160 (High stream).
- Model `models/helm-v1.pt` (not committed, same rule as yolo11n.pt) and
  `configs/helmet/zones_*.json` come from the SHE project, which owns
  training, annotation policy and evaluation. **Do not retrain or retune
  the model here**; thresholds live in `vision/config.py` (`HELMET_*`).
- Evidence: `HELMET_EVIDENCE_DIR` (default
  `~/.smart-cctv-monitor/helmet_evidence/<date>/`), 3 JPEGs per violation,
  served only via `GET /api/helmet/violations/{id}/evidence/{kind}`.
- **Shadow mode.** `no_helmet` was validated on 10 boxes / 4 people only.
  Every violation is `pending` until a person confirms/rejects it; there
  is no tap-card correlation, so no violation identifies anyone.
- UI: `frontend/helmet.html` + `js/helmet.js` (control, live MJPEG, table,
  review, Excel export, filtered delete) and an "Analytic" select in the
  Add-camera form.
- Retention: `run_retention_cleanup.py` deletes helmet evidence on the
  snapshot period (it shows faces) and violation rows on the record period.
- Not done: ~4 fps on this CPU at stride 2 -- real-time 4K needs a GPU.

### Configuration and frame fit (2026-11-12)

- **Secrets in `<repo>/.env`** (gitignored, template `env.example`), loaded once
  by `backend/app/__init__.py` via python-dotenv; a variable set in the real
  environment wins. A camera's **Credential ref** is the variable name; the
  value is the **token only** (the part after `7441/` and before `?`), never
  the full `rtsps://` URL -- a full URL there was the cause of "camera won't
  start" more than once.
- **Speed frame fit:** a source larger than the calibration's
  `frame_width/height` with the same aspect ratio is scaled down per frame
  (`vision/video/resize.py`), so a 4K main stream can reuse a 720p
  calibration; another aspect ratio is rejected at start. The calibration
  wizard now saves `frame_width/height`; older calibrations without them are
  used as-is. `scripts/import_calibration.py` loads a
  `configs/cameras/*.json` calibration into the DB without re-clicking.
- **Helmet test plan & tooling:** `scripts/eval_helmet_normal.py` measures
  false alarms per hour on normal footage (resumable per 5-min segment);
  results and faces stay under `~/.smart-cctv-monitor/eval_helmet/`.

**Explicitly out of scope. Do not implement these, even partially, even if it seems trivial or helpful:**
- FR-26 (role-based authorization / operator vs supervisor roles) — M2.
  `get_current_user` only proves *a* valid admin is logged in; it does not
  yet gate every endpoint besides the snapshot one, and that's deliberate
  until M2
- continuous/homography-based speed estimation over a sliding window (M3)
- Docker (M2)
- Statistics/85th-percentile reporting (FR-21, M2.3)
- indexes beyond what M1 needs (PRD §12.3 defers `speed_records` indexes until ~100k rows), `vehicle_detections`/per-frame storage (PRD §12.3, explicitly excluded from M1)
- model training or fine-tuning — the speed pipeline uses pretrained COCO weights only. The helmet module (§6.9) loads a custom model trained **elsewhere** (SHE project); training it here is still out of scope

If a task appears to require something from the out-of-scope list, stop and tell me rather than building it.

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

- ~~Calibration wizard's "World width"/"World height" labels read as
  ambiguous~~ -- **FIXED** 2026-09-30. The old label ("far/near edge
  (P1-P2 / P4-P3)") for World width could be misread as "the distance
  from P1-P2 to P4-P3" (which is actually World height) rather than its
  correct meaning ("the length of edge P1-P2, which equals the length of
  edge P4-P3"). This caused a real mis-calibration while calibrating the
  live RTSP camera (26.25m typed into the wrong field, producing a
  homography with width/height transposed) -- caught only because the
  computed zone distance (3.57m) didn't match the physically known
  ~14.7m. Labels in `frontend/calibrate.html` now spell out which
  measurement each field wants.
- ~~Saving a valid calibration didn't update the camera's status~~ --
  **FIXED** 2026-09-30. `backend/app/api/calibrations.py::create_calibration`
  computed and stored the homography/zone-distance but never touched
  `camera.status`, so a camera with a fresh, valid, active calibration
  kept reporting `"unconfigured"` (FR-04) indefinitely.

Carried forward from M0.3, M0.4, M0.5, and M1.1 (`docs/progress.md` has
full evidence for all four; `docs/accuracy_report.md` has the M0.5
accuracy detail). Keep them in mind wherever new work depends on track ID
continuity, class labels, or trusts the DTNTF calibration's numbers as
final:

- ~~`POST /api/cameras/start` doesn't return HTTP 409 for an uncalibrated
  camera`~~ — **RESOLVED in M1.2** (`cameras.py::start_camera` catches
  `CalibrationError` and returns 409 with `reason: calibration_required`).
  This item sat here, contradicting `docs/progress.md`'s own M1.2 section,
  from M1.3 through M1.5 with nobody noticing — it had no regression test
  until `tests/integration/test_start_uncalibrated_camera.py`, added
  during the M1.6 documentation cleanup. Lesson: don't let a "known
  issues" list outlive the fix.
- **Calibration status**: see `## Calibration debt` above for the current,
  correct state (physically measured, GPS validation still pending) — do
  not describe it as "back-solved" or "tentative" anywhere else in this
  document; that was true through M0.5 only.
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
