# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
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

# NMS IoU threshold passed to YOLO. Ultralytics' default (0.7) lets two
# overlapping boxes on one object through (rider+motorcycle, or a box on the
# object behind a car); ByteTrack then treats the second box as a new vehicle
# and the track ID flips. At 0.5, duplicate box pairs over five clips fell
# from 324 to 1 and ID hand-offs from 15 to 10; lower (0.4-0.45) starts to
# cost real detections for little extra gain.
NMS_IOU_THRESHOLD = 0.5

# Ground-contact-point trail length for the M0.3 tracking-stability check
# (scripts/test_tracking.py). 30 points at the validation clip's 30fps is
# about 1 second of recent movement -- long enough to see whether a track's
# path is smooth or has jumped to a different vehicle.
TRACKING_TRAIL_LENGTH = 30

# FR-12: plausibility window for line-crossing speed estimates. Speeds
# outside this range are flagged "implausible" and excluded from statistics,
# but still stored -- silent partial measurements are a defect per FR-12.
MIN_PLAUSIBLE_SPEED_KMH = 3.0
MAX_PLAUSIBLE_SPEED_KMH = 150.0

# FR-12: default frame limit for a track that crossed the entry (or exit)
# line but never reaches the other one. ~5s at the validation clips' 30fps --
# long enough for a real vehicle to cross a realistic zone, short enough not
# to hold stale state for tracks ByteTrack has already dropped.
DEFAULT_ZONE_TIMEOUT_FRAMES = 150

# FR-06: a computed homography is verified by round-tripping the 4
# calibration points through its inverse; each point's reprojection error
# must be under this many pixels or the calibration is rejected.
REPROJECTION_ERROR_THRESHOLD_PX = 2.0

# FR-24: RTSP reconnect backoff ceiling. Real camera outages (power cycle,
# network blip, brief congestion) commonly resolve within seconds to a
# couple of minutes; capping the exponential backoff here keeps recovery
# detection responsive without hammering a genuinely-down camera forever.
RTSP_RECONNECT_BACKOFF_CEILING_SECONDS = 30.0

# FR-24: a single failed RTSP read is often just one dropped network
# packet, not the stream actually going down -- reconnecting (and
# resetting tracker state) on every isolated miss would needlessly
# destroy track continuity over ordinary network jitter. Only treat the
# stream as lost after this many consecutive read failures.
MAX_CONSECUTIVE_RTSP_READ_FAILURES = 10

# A track whose first-to-last ground-contact point displacement is below
# this many pixels is treated as a parked/static object or flicker artefact,
# not real traffic, and is excluded from speed estimation. Derived from the
# DTNTF diagnosis (outputs/debug/crossing_debug.jpg): real moving vehicles
# displaced 700+ px over their tracked lifetime, while parked-motorcycle
# flicker tracks displaced at most ~40px.
MIN_TRACK_DISPLACEMENT_PX = 100

# --- Helmet violations (PRD §6.9, FR-27/FR-28) -------------------------------
# Classes of the custom helm-v1 model (trained in the SHE project). Not COCO --
# kept apart from VEHICLE_CLASS_IDS on purpose so the speed pipeline can never
# pick these up by accident.
HELMET_CLASS_IDS: dict[int, str] = {
    0: "helmet",
    1: "no_helmet",
    2: "rider",
    3: "motorcycle",
}
HELMET_CLASS_HELMET, HELMET_CLASS_NO_HELMET, HELMET_CLASS_RIDER, HELMET_CLASS_MOTORCYCLE = 0, 1, 2, 3

# helm-v1 was trained at 1280. Inferring at any other size degrades accuracy
# silently -- this is not the speed pipeline's 640.
HELMET_INFERENCE_SIZE = 1280

# Low on purpose: this is what the tracker receives. The decision to record a
# violation is made later by HELMET_EVENT_CONF + the per-rider vote.
HELMET_TRACK_CONF = 0.10

# Strongest no_helmet confidence a rider's track must reach to become a
# violation. 0.40 on the SHE v1 validation set: 7 of 10 violations caught, 1
# false flag over 173 natural-distribution frames -- and that false flag was a
# pedestrian, which association removes anyway. Tune from reviewer capacity in
# shadow mode, not from mAP.
HELMET_EVENT_CONF = 0.40

# A rider must be seen in at least this many processed frames before a verdict
# is allowed; fewer is not enough evidence to vote on.
HELMET_MIN_FRAMES = 8

# Fraction of a rider's frames that must say no_helmet.
HELMET_MIN_VOTE_RATIO = 0.60

# A track split across two lanes has no lane it can be attributed to -- drop it
# rather than guess.
HELMET_MIN_LANE_RATIO = 0.80

# A rider track is closed (and judged) after this many processed frames
# without being seen.
HELMET_LOST_AFTER_FRAMES = 15

# Process 1 of every N frames. The portal cameras send 24 fps 4K; yolo26s at
# 1280 cannot keep up with that on CPU. Raise until processing keeps up, but a
# rider still needs HELMET_MIN_FRAMES processed frames inside the zone.
HELMET_FRAME_STRIDE = 2
