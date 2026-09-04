"""Draw detection boxes, class labels, and confidence onto a frame."""
import cv2
import numpy as np

from vision.detection.detector import Detection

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
