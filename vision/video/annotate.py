"""Draw detection boxes, class labels, and confidence onto a frame."""
import cv2
import numpy as np

from vision.detection.detector import Detection
from vision.tracking.tracker import TrackedVehicle

BOX_COLOR = (0, 200, 0)
BOX_THICKNESS = 2
FONT = cv2.FONT_HERSHEY_SIMPLEX
FONT_SCALE = 0.5
FONT_THICKNESS = 1
LABEL_PADDING = 4

FPS_OVERLAY_FONT = cv2.FONT_HERSHEY_SIMPLEX
FPS_OVERLAY_SCALE = 0.6
FPS_OVERLAY_THICKNESS = 1
FPS_OVERLAY_TEXT_COLOR = (255, 255, 255)
FPS_OVERLAY_BG_COLOR = (0, 0, 0)
FPS_OVERLAY_PADDING = 6
FPS_OVERLAY_LINE_GAP = 4

# Large and bold on purpose: a track ID is the thing an M0.3 spot-check
# (follow one vehicle's ID entry to exit) needs to read at a glance.
TRACK_ID_FONT = cv2.FONT_HERSHEY_SIMPLEX
TRACK_ID_FONT_SCALE = 1.0
TRACK_ID_FONT_THICKNESS = 2
TRACK_ID_TEXT_COLOR = (255, 255, 255)

GROUND_CONTACT_RADIUS = 5
GROUND_CONTACT_COLOR = (0, 0, 255)

TRAIL_MAX_THICKNESS = 4
TRAIL_MIN_THICKNESS = 1


def annotate_frame(frame: np.ndarray, detections: list[Detection]) -> np.ndarray:
    annotated = frame.copy()
    frame_height, frame_width = annotated.shape[:2]

    for det in detections:
        x1, y1, x2, y2 = det.box
        cv2.rectangle(annotated, (x1, y1), (x2, y2), BOX_COLOR, BOX_THICKNESS)

        label = f"{det.class_name} {det.confidence:.2f}"
        (text_w, text_h), _ = cv2.getTextSize(label, FONT, FONT_SCALE, FONT_THICKNESS)
        label_box_w = text_w + 2 * LABEL_PADDING
        label_box_h = text_h + 2 * LABEL_PADDING

        # Default: label sits just above the box. If the box is near the top
        # edge, that would push the label off-frame, so put it just inside
        # the box instead.
        if y1 - label_box_h < 0:
            label_top = y1
        else:
            label_top = y1 - label_box_h
        label_bottom = label_top + label_box_h

        # Clamp horizontally so the label never runs off the left/right edge.
        label_left = min(max(x1, 0), frame_width - label_box_w)
        label_right = label_left + label_box_w

        cv2.rectangle(annotated, (label_left, label_top), (label_right, label_bottom), BOX_COLOR, cv2.FILLED)
        text_origin = (label_left + LABEL_PADDING, label_bottom - LABEL_PADDING)
        cv2.putText(annotated, label, text_origin, FONT, FONT_SCALE, (0, 0, 0), FONT_THICKNESS, cv2.LINE_AA)

    return annotated


def _color_for_track_id(track_id: int) -> tuple[int, int, int]:
    """Deterministic BGR color for a track ID.

    Derived from the ID itself (via hue), not from the order IDs first
    appear -- so the same ID always renders the same color across frames and
    across separate runs, which is what lets an ID switch show up visually
    as a box's color changing mid-sequence.
    """
    hue = (track_id * 47) % 180  # OpenCV hue range is 0-179
    hsv_pixel = np.uint8([[[hue, 220, 255]]])
    b, g, r = cv2.cvtColor(hsv_pixel, cv2.COLOR_HSV2BGR)[0][0]
    return int(b), int(g), int(r)


def _draw_trail(frame: np.ndarray, track_id: int, points: list[tuple[int, int]]) -> None:
    """Draw one track's recent ground-contact points as a line, oldest to
    newest, thinnest to thickest. Mutates `frame` in place.

    Uses the same per-ID color as that track's box, so the trail and the box
    read as one object. A stable track's trail is a smooth line following
    the road; an ID switch -- the same ID suddenly attached to a different
    vehicle -- shows up as the trail jumping to a different position. That
    visual tell is the entire reason this function exists (M0.3 verification,
    scripts/test_tracking.py).
    """
    points = list(points)
    if len(points) < 2:
        return

    color = _color_for_track_id(track_id)
    last_index = len(points) - 1
    for i in range(1, len(points)):
        age_fraction = i / last_index  # 0 = oldest segment, 1 = newest
        thickness = round(TRAIL_MIN_THICKNESS + (TRAIL_MAX_THICKNESS - TRAIL_MIN_THICKNESS) * age_fraction)
        cv2.line(frame, points[i - 1], points[i], color, thickness, cv2.LINE_AA)


def annotate_tracking_frame(
    frame: np.ndarray,
    tracked_vehicles: list[TrackedVehicle],
    trails: dict[int, list[tuple[int, int]]] | None = None,
) -> np.ndarray:
    """Draw each tracked vehicle's box (colored per track ID), its ID, class
    name, its ground-contact point (FR-11, vision/tracking/tracker.py), and,
    if `trails` is given, its recent-movement trail.

    `trails` maps track_id -> recent ground-contact points, oldest first
    (see scripts/test_tracking.py, which owns that history). Only vehicles
    present in `tracked_vehicles` get a trail drawn, and trails are drawn
    first so the boxes sit on top of them, not the other way round.
    """
    annotated = frame.copy()
    frame_height, frame_width = annotated.shape[:2]

    if trails:
        for vehicle in tracked_vehicles:
            points = trails.get(vehicle.track_id)
            if points:
                _draw_trail(annotated, vehicle.track_id, points)

    for vehicle in tracked_vehicles:
        color = _color_for_track_id(vehicle.track_id)
        x1, y1, x2, y2 = vehicle.box
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, BOX_THICKNESS)
        cv2.circle(annotated, vehicle.ground_contact_point, GROUND_CONTACT_RADIUS, GROUND_CONTACT_COLOR, cv2.FILLED)

        id_label = f"ID {vehicle.track_id}"
        class_label = f"{vehicle.class_name} {vehicle.confidence:.2f}"
        (id_w, id_h), _ = cv2.getTextSize(id_label, TRACK_ID_FONT, TRACK_ID_FONT_SCALE, TRACK_ID_FONT_THICKNESS)
        (cls_w, cls_h), _ = cv2.getTextSize(class_label, FONT, FONT_SCALE, FONT_THICKNESS)

        block_w = max(id_w, cls_w) + 2 * LABEL_PADDING
        block_h = id_h + cls_h + 3 * LABEL_PADDING

        # Same edge-clamping approach as annotate_frame(): stack the label
        # above the box by default, fall back inside it near the top edge.
        block_top = y1 if y1 - block_h < 0 else y1 - block_h
        block_left = min(max(x1, 0), frame_width - block_w)

        cv2.rectangle(annotated, (block_left, block_top), (block_left + block_w, block_top + block_h), color, cv2.FILLED)

        id_baseline_y = block_top + LABEL_PADDING + id_h
        cv2.putText(
            annotated, id_label, (block_left + LABEL_PADDING, id_baseline_y),
            TRACK_ID_FONT, TRACK_ID_FONT_SCALE, TRACK_ID_TEXT_COLOR, TRACK_ID_FONT_THICKNESS, cv2.LINE_AA,
        )
        cls_baseline_y = id_baseline_y + LABEL_PADDING + cls_h
        cv2.putText(
            annotated, class_label, (block_left + LABEL_PADDING, cls_baseline_y),
            FONT, FONT_SCALE, TRACK_ID_TEXT_COLOR, FONT_THICKNESS, cv2.LINE_AA,
        )

    return annotated


def draw_fps_overlay(frame: np.ndarray, video_fps: float, processing_fps: float) -> np.ndarray:
    """Draw two explicitly labelled FPS readouts in the top-left corner.

    "Video FPS" (the source's recording rate) and "Processing FPS" (how fast
    this pipeline is actually handling frames) mean different things -- one
    is a timing-calculation input, the other a performance metric -- and
    must never be collapsed into a single unlabelled number.

    Mutates `frame` in place. Call this after annotate_frame(), which
    already returns a fresh copy, so there is no need to copy twice.
    """
    lines = [
        f"Video FPS: {video_fps:.2f}",
        f"Processing FPS: {processing_fps:.2f}",
    ]

    y = FPS_OVERLAY_PADDING
    for line in lines:
        (text_w, text_h), baseline = cv2.getTextSize(
            line, FPS_OVERLAY_FONT, FPS_OVERLAY_SCALE, FPS_OVERLAY_THICKNESS
        )
        box_top_left = (FPS_OVERLAY_PADDING, y)
        box_bottom_right = (
            FPS_OVERLAY_PADDING + text_w + FPS_OVERLAY_PADDING,
            y + text_h + baseline + FPS_OVERLAY_PADDING,
        )
        cv2.rectangle(frame, box_top_left, box_bottom_right, FPS_OVERLAY_BG_COLOR, cv2.FILLED)
        text_origin = (FPS_OVERLAY_PADDING * 2, y + text_h + FPS_OVERLAY_PADDING // 2)
        cv2.putText(
            frame, line, text_origin, FPS_OVERLAY_FONT, FPS_OVERLAY_SCALE,
            FPS_OVERLAY_TEXT_COLOR, FPS_OVERLAY_THICKNESS, cv2.LINE_AA,
        )
        y = box_bottom_right[1] + FPS_OVERLAY_LINE_GAP

    return frame
