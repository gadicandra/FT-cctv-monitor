"""Shared configuration for the vision pipeline: class IDs, thresholds, model paths.

CLAUDE.md: configurable values live here or in CLI arguments, never hardcoded
mid-function.
"""

# COCO class IDs this product detects (FR-09 names all four vehicle classes;
# see the scope note below for why only two are enabled here).
# Defined once here so no other module repeats the literals.
#
# Scope dikurangi ke car dan motorcycle saja berdasarkan review M0.2.
# Bus dan truck di-disable karena dominan misklasifikasi di footage ini.
# Bisa di-enable kembali per deployment jika footage-nya mendukung.
# (5: "bus", 7: "truck" -- see docs/progress.md for the confidence-distribution
# data behind this decision.)
VEHICLE_CLASS_IDS: dict[int, str] = {
    2: "car",
    3: "motorcycle",
}

# Per-class confidence thresholds, derived from scripts/analyze_detections.py
# runs against video1_dev.mp4 (M0.2 confidence-distribution review). A single
# global threshold either let in car/motorcycle false positives or cut real
# detections, because the two classes have different confidence
# distributions in this footage -- so each class is filtered separately.
CLASS_CONFIDENCE_THRESHOLDS: dict[int, float] = {
    2: 0.20,  # car
    3: 0.12,  # motorcycle
}

# Passed as YOLO's own conf= filter. Must stay at or below the lowest value
# in CLASS_CONFIDENCE_THRESHOLDS, or YOLO discards a detection before the
# per-class filter above ever gets a chance to see it.
YOLO_RAW_CONFIDENCE = 0.10

# YOLO runs inference at this size regardless of source resolution. PRD
# section 10.1: ingest at up to 1080p, infer at 640 -- running inference at
# native resolution costs roughly 3x the compute for negligible accuracy
# gain on vehicle-sized objects.
DEFAULT_INFERENCE_SIZE = 640

# Ground-contact-point trail length for the M0.3 tracking-stability check
# (scripts/test_tracking.py). 30 points at the validation clip's 30fps is
# about 1 second of recent movement -- long enough to see whether a track's
# path is smooth or has jumped to a different vehicle.
TRACKING_TRAIL_LENGTH = 30
