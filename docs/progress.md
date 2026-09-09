# Progress log

## M0.4 — calibration and line-crossing speed estimation (2026-09-08)

### FR-06 (homography) and FR-08 (measurement zone): three calibration iterations

The DTNTF camera (`Video_DTNTF_2.mp4`, 1464x828, standardized to this
resolution mid-M0.4 — see below) needed three calibration attempts before
producing a usable entry line, each for a different reason:

1. **`Video_DTNTF.mp4` (old, 1464x550, now archived — not used for
   development past this point).** Entry line sat at the very top of the
   frame (the calibration quad's own far edge). `scripts/run_speed.py`
   showed 6 of 9 entered vehicles (67%) timing out before the exit line.
2. **`Video_DTNTF_2.mp4` (1464x828), first attempt.** Quad geometrically
   correct — margins confirmed, transverse to the road, confirmed by visual
   review — but the *same* failure recurred: 0 of 8 entered vehicles
   completed. A frame-by-frame diagnostic (`crosses_line()` called directly
   on real tracked trajectories, plus a raw YOLO pass at the 0.10 confidence
   floor) proved the entry line sat outside YOLO's actual detection range in
   this wider FOV: every real vehicle's first-ever tracked point was already
   past the entry line. Confirmed this was a detector/FOV limitation, not a
   `crosses_line()` bug, by replaying real consecutive-frame pairs through
   it directly and getting the mathematically correct `False` every time.
   Debug visualization: `outputs/debug/crossing_debug.jpg`.
3. **Entry line repositioned from real data.** Moved off the quad's far
   edge (`P1->P2`) to a new line derived from the 6 confirmed real
   vehicles' first-detected `y` positions (mean ≈281px, +35px stabilization
   margin → y=316), with both endpoints placed on the *already-confirmed*
   quad's own left/right edges (interpolated at that y, not re-clicked).
   The quadrilateral (`image_points`) itself was never changed across any
   of this — only `entry_line`.

**Reprojection error: 0.000000px** on all 4 quadrilateral points throughout
(the quad was never touched). **Zone distance: 12.9784m**, computed via
homography (`vision/calibration/homography.py::compute_zone_distance`), not
equal to `world_height_m` (25.0m) since the entry line no longer coincides
with the quad's far edge — recorded with a `zone_distance_note` field in
`configs/cameras/dtntf.json` explaining why.

Zone length is short of PRD §8.4's recommended 20-30m, because of the
detector blind spot at the far end of this camera's FOV, not a calibration
choice. Recomputing PRD §8.4's worst-case timing-error method directly from
this system's actual measured fps (29.583333, not the 15fps PRD's own table
implies) and the actual 12.9784m zone: **~2.9% at 40 km/h** (1.82% at the
observed mean of 25.1 km/h, 2.44% at the observed max of 33.7 km/h) — a
naive length-only rescaling of PRD's own 10m/40km/h row would suggest 5.7%,
but that assumes PRD's implicit 15fps reference camera, and this camera
runs at roughly double that, which roughly halves the real per-frame
timing uncertainty. Still worth a longer zone in a future recalibration
once the detector's blind spot is addressed separately (e.g. tuned
confidence thresholds for distant/small objects, or a camera
position/zoom change) — accepted for M0.4, not treated as fixed.

### FR-12 bug fix: `crosses_line()` on-the-line edge case

`crosses_line()`'s original design deliberately treats a point landing
exactly on the line (`side == 0`) as "not crossing," needed to correctly
reject a vehicle moving *along* the line rather than through it. This has a
real failure mode: if a track's sampled trajectory lands exactly on the
line for one frame, the true crossing gets split into `(before, on-line)`
and `(on-line, after)` pairs, and *neither* resolves as a crossing under
the original 2-point-only contract — silently losing 2 of 6 real
completions in the calibration-3 run above (tracks 42 and 166).

Fixed by adding `crosses_line_carrying_forward()`
(`vision/speed/line_crossing.py`): tracks a per-line "last unambiguous
reference point" that is not advanced past an on-the-line point, so the
crossing test compares against the true last-known side regardless of how
many consecutive frames sit on the line. `crosses_line()` itself is
unchanged (still correct, still tested standalone) — `SpeedEstimator` now
keeps two of these reference points per pending track
(`entry_reference_point`, `exit_reference_point`) instead of one shared
`prev_point`. Tested in
`tests/unit/test_line_crossing.py::TestCrossesLineCarryingForward` (3/3
pass): on-line-then-opposite-side detects a crossing, on-line-then-same-side
does not, multiple consecutive on-line points are handled without crashing
or resolving early. Full suite after the fix: 25/25 pass.

### Speed results (`Video_DTNTF_2.mp4`, `scripts/run_speed.py`)

| | |
|---|---|
| Vehicles completed the zone | 5 / 6 real vehicles identified in diagnosis (83%) |
| Speed range | 20.0 - 33.7 km/h |
| Mean / median | 25.1 / 24.2 km/h |
| Implausible (FR-12, 3-150 km/h window) | 0 |
| Direction | 5 `masuk`, 0 `keluar` |

All plausible for a residential/campus road with visible speed bumps. The
33.7 km/h motorcycle exceeds the configured `speed_limit_kmh: 30` but is
still well inside FR-12's plausibility window — overspeed *flagging* is
FR-15 (M1), not built yet, so this is recorded, not flagged.
`outputs/speed_records/dtntf_speeds.csv` columns: `track_id,
vehicle_class, speed_kmh, direction, entry_frame, exit_frame,
elapsed_seconds, zone_distance_m, quality_flag`.

### Ghost-track filtering

27 of 33 tracked objects in `Video_DTNTF_2.mp4` were static/parked
motorcycles or flicker artifacts sitting near the entry line's earlier
(rejected) position — none moved more than ~40px over their tracked
lifetime, vs. 700+ px for a real vehicle traversal.
`vision.config.MIN_TRACK_DISPLACEMENT_PX = 100` +
`vision.tracking.tracker.track_displacement()` filter these out in a
pre-pass (`scripts/run_speed.py::find_ghost_track_ids`) before they ever
reach `SpeedEstimator`, preventing false entry crossings. This pre-pass
doubles per-video processing time (one tracking-only pass, one full pass)
— accepted for now, not optimized.

### Known limitations carried into M0.5

- **Track 76 lost to tracking fragmentation** before reaching the exit
  line (last seen frame 409, mid-zone) — the same class of ID-fragmentation
  issue documented in M0.3 (`ID 11 -> 19` in `video1_dev.mp4`), now
  confirmed on a second video. Not fixed this milestone (explicitly
  deferred, not a crossing-logic issue).
- **Ghost-track filtering is brute-force**: a fixed 100px total-displacement
  threshold, derived from this one video's data, not a principled model of
  "parked vs. moving." Works here; may need tuning per camera/footage.
- **No `keluar` (outbound) vehicles observed** in this clip — direction
  handling (`direction_b`, exit-then-entry) is unit-tested but has zero
  real-world completions to confirm against. A traffic-pattern property of
  this specific clip, not a code gap.
- **No ground-truth speed measurements yet** (GPS or stopwatch) — every
  number above is "plausible," not "validated." M0.5's job.
- **Zone length (12.98m) is short of PRD §8.4's 20-30m recommendation**,
  due to the detector's blind spot at the far end of this camera's FOV (see
  above) — accepted for M0.4, should be revisited before this becomes a
  production calibration.

## M0.2 — confidence-distribution review (2026-09-04)

Visual review of the annotated M0.2 output on `video1_dev.mp4` found false
positives. Before changing any threshold, `scripts/analyze_detections.py` was
built to measure the per-class confidence distribution and export the
lowest-confidence crops of each class for manual inspection.

**Scope dikurangi ke car dan motorcycle saja berdasarkan review M0.2. Bus dan
truck di-disable karena dominan misklasifikasi di footage ini. Bisa di-enable
kembali per deployment jika footage-nya mendukung.**

This is a deviation from PRD.md FR-09, which names all four COCO vehicle
classes (car, motorcycle, bus, truck). The deviation is scoped to this
footage, not the product design — `bus` and `truck` remain defined in COCO
and can be re-enabled in `vision/config.py` for a camera/deployment where the
footage supports them.

Follow-up findings from the crop review:

- `car` and `motorcycle` confidence distributions differ enough in this
  footage that a single global threshold either let through false positives
  or cut real detections. Per-class thresholds were introduced instead:
  `vision/config.py::CLASS_CONFIDENCE_THRESHOLDS = {2: 0.20, 3: 0.12}`.
  YOLO's own `conf=` filter is set to `YOLO_RAW_CONFIDENCE = 0.10` (below both
  values), so the per-class filter in `vision/detection/detector.py` sees
  every candidate detection before deciding.
- `bus` and `truck` detections in this footage never exceeded ~0.47
  confidence and were visually misclassifications on review (see the low
  min/mean/max in the before/after data below).

### Before vs after (video1_dev.mp4, 754 frames)

Detection counts, `scripts/analyze_detections.py`:

| Class | Before (conf ≥ 0.1, 4 classes) | After (CLASS_CONFIDENCE_THRESHOLDS, 2 classes) |
|---|---|---|
| car | 3333 | 1853 |
| motorcycle | 1903 | 1666 |
| bus | 4 | disabled |
| truck | 74 | disabled |

Processing FPS (`scripts/run_offline.py`, same video, detection + annotate +
write): 24.10 FPS after the change. A direct detection-only benchmark at the
old settings (conf=0.4, 4 classes) measured 26.38 FPS vs 28.03 FPS at the new
settings (per-class thresholds, 2 classes) — no meaningful regression; the
small gain is consistent with NMS having fewer candidate classes to resolve.
Confidence filtering happens after YOLO's forward pass, so it was never
expected to change inference cost.

Confirmed example (frame 530): the old pipeline labelled a black hatchback
`truck 0.47` — a genuine misclassification, not a real truck. The new
pipeline correctly labels the same vehicle `car 0.38`. Frames 529-531, 539,
552-553 all showed the same `truck` misclassification in the old output at
conf 0.42-0.47 and are gone in `video1_dev_annotated_v2.mp4`.

**Known residual limitation:** a low-confidence `car` false positive
(`car 0.28`) still appears in that same frame on what looks like a road
marking or distant background object, not a vehicle. `CLASS_CONFIDENCE_THRESHOLDS`
reduces false positives, it does not eliminate them — worth another
confidence-distribution pass if this recurs often once tracking (M0.3) makes
it easier to tell a one-frame flicker from a real object.

## M0.3 — ByteTrack tracking verification (2026-09-04)

### FR-10 (multi-object tracking) and FR-11 (ground-contact point)

- **FR-11 — PASS.** `ground_contact_point()` in `vision/tracking/tracker.py`
  returns `(x_center, y_bottom)`, not the box centroid. Unit-tested in
  `tests/unit/test_ground_contact.py` (4/4 pass): the literal box-to-point
  case, two frame-boundary edge cases, and a property test asserting
  `ground_contact_y > centroid_y` for every box with positive height — the
  case that would catch a regression back to a centroid calculation.
- **FR-10 — conditional pass.** The PRD §20 spot-check ("pick one vehicle,
  follow its ID entry to exit, no switch") holds: `ID 1` and `ID 2` (a car
  and a background car) tracked continuously with zero switches across a
  90-frame verification segment (frames 388-477), confirmed by visual
  inspection of the annotated frames. See "Known limitations" below for the
  caveat found in the same review.

### Tracker

`vision/tracking/tracker.py::VehicleTracker` wraps `model.track()` with
`tracker="bytetrack.yaml"` and `persist=True`. **No parameters changed from
Ultralytics' stock ByteTrack config** — `track_buffer`, `match_thresh`,
`track_high_thresh`, `track_low_thresh` are all at their defaults. Per-class
confidence filtering (`CLASS_CONFIDENCE_THRESHOLDS`, above) is re-applied
after tracking, same as detection — tracking does not bypass it.

### Scale of verification

Full-video audit (`scripts/audit_tracking.py`, `video1_dev.mp4`, 754 frames):

- **70 unique track IDs** assigned across the video.
- **0 ground-contact-point-jump flags** (the heuristic aimed at "ID suddenly
  attached to a different vehicle's position") — none fired, out of 70
  tracks and 16 total flags raised.
- **1 confirmed ID switch, found by manual visual review, not by the
  automated audit:** `ID 11 -> ID 19` (a motorcyclist, frames ~398-405 in
  the 90-frame segment above). `ID 11` was mislabeled `car` at low
  confidence, lost, then reacquired two frames later as a new ID, correctly
  labeled `motorcycle`. This is a *fragmentation*-type switch (the ID number
  changes), which `audit_tracking.py`'s per-ID heuristics cannot detect by
  construction — they only compare a single ID's own history, and a
  fragmentation switch is by definition a break between two different ID
  numbers.
- **3 tracks flagged for a mid-track class change** (`51`, `399`, `421`):
  visually confirmed as classification instability on a *stable* track ID
  (flipping `car` <-> `motorcycle` frame to frame), not an ID switch. Does
  not affect speed estimation, since FR-12 keys off track ID continuity, not
  the class label. To be addressed with majority-vote classification over a
  track's history in a later milestone.
- **4 tracks flagged for a >60% box-area jump** (`126`, `188`, `292`,
  `310`): visually confirmed as vehicles approaching the camera (expected
  perspective growth as a vehicle gets closer), not ID switches.

### Processing FPS: tracking vs. detection-only

| Pipeline | video1_dev.mp4, 754 frames |
|---|---|
| M0.2 detection-only (`run_offline.py`, pre-tracking) | 24.10 FPS |
| M0.3 tracking (`run_offline.py`, detect+track+annotate+trail+write) | 24.17 FPS |

No measurable overhead from ByteTrack on this hardware — its Kalman-filter
prediction and IoU matching are negligible next to YOLO's own inference
cost.

### Known limitations

- **Fragmentation-type ID switches on low-confidence, small/distant
  motorcyclists** (the `ID 11 -> 19` case above). Not caught by the
  automated per-ID audit heuristics — only a manual, cross-ID visual review
  can find this class of switch.
- **Duplicate "ghost" tracks:** two overlapping IDs on the same physical
  rider observed simultaneously at frames ~429-432 (`IDs 19/27`) and
  ~460-470 (`IDs 45/57`), both near the motorcycle confidence floor (0.12).
- **High short-track noise:** in one full-video run, 31 of 70 tracks (44%)
  lasted fewer than 5 frames — consistent with the flicker/ghost pattern
  above rather than real vehicles.
- **Classification instability** on 3 tracks (car <-> motorcycle flips) —
  the track ID itself stays stable; only the class label wobbles.

### Verification tooling

- `scripts/test_tracking.py` — processes a fixed-length segment (default 90
  frames) and draws, per vehicle: a box and ID colored consistently per
  track ID, the class name, the ground-contact point, and a **fading
  tracking trail** (`vision.config.TRACKING_TRAIL_LENGTH = 30` recent
  ground-contact points, thin-to-thick, drawn under the box). The trail
  turns "is this ID stable?" into something visible at a glance: a smooth
  line means a clean track; a discontinuous jump would mean a swap-type
  switch. On this footage the trail's main signal turned out to be
  jitter/zigzag on the low-confidence duplicate-track cluster, rather than a
  dramatic cross-frame jump.
- `scripts/audit_tracking.py` — full-video, per-track statistics (first/last
  frame, frame count, gap count, class set, average box area) plus the
  three heuristic flags used above, narrowing 754 frames down to specific
  frame numbers worth a manual look instead of eyeballing the whole video.

### Conclusion

ByteTrack tracking is stable enough to proceed to M0.4. No tracker
parameter tuning was applied, and none is judged necessary right now. The
one confirmed fragmentation-type switch and the classification-flip tracks
are carried forward as known issues (see `CLAUDE.md`), not treated as
blockers — none of them affect the cars that make up most of this
footage's traffic, and none block building calibration/zone/line-crossing
logic, which is independent of this limitation.
