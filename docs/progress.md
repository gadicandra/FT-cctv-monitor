# Progress log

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
