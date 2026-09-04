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

