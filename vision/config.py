"""Shared configuration for the vision pipeline: class IDs, thresholds, model paths.

CLAUDE.md: configurable values live here or in CLI arguments, never hardcoded
mid-function.
"""

# COCO class IDs for the four vehicle classes this product detects (FR-09).
# Defined once here so no other module repeats the literals.
VEHICLE_CLASS_IDS: dict[int, str] = {
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}

# Below this, YOLO keeps proposing boxes on noise and partial/occluded
# fragments; above it, real vehicles that are partially occluded start
# getting dropped. 0.4 is a starting point, not a validated value -- FR-09's
# acceptance criteria (>=80% detection rate in-zone) is what should actually
# tune this, once a zone and tracking exist to measure it against.
DEFAULT_CONFIDENCE_THRESHOLD = 0.4

# YOLO runs inference at this size regardless of source resolution. PRD
# section 10.1: ingest at up to 1080p, infer at 640 -- running inference at
# native resolution costs roughly 3x the compute for negligible accuracy
# gain on vehicle-sized objects.
DEFAULT_INFERENCE_SIZE = 640
