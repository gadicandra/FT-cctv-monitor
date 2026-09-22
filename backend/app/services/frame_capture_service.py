"""Bridge for FR-05 reference-frame capture.

backend/app/api/ must never import vision/ directly (FR-23) -- this module
is that bridge, the same role calibration_service.py and
CVWorker._load_calibration() play elsewhere.
"""
from pathlib import Path

import cv2

from vision.video.capture import VideoFileCapture, VideoOpenError

REPO_ROOT = Path(__file__).resolve().parents[3]
REFERENCE_FRAME_DIR = REPO_ROOT / "outputs" / "calibration_frames"


class FrameCaptureError(Exception):
    """Raised when a reference frame cannot be captured from the camera's source."""


def get_reference_frame_path(camera_id: int) -> Path:
    """Where this camera's reference frame is (or would be) stored.

    One frame per camera, always at this path -- a fresh capture
    overwrites it. FR-05 only requires the latest capture to be
    redisplayable, not a history of captures.
    """
    return REFERENCE_FRAME_DIR / f"camera_{camera_id}.jpg"


def capture_reference_frame(camera_id: int, source_type: str, source_url: str) -> tuple[Path, int, int]:
    """Grab the first frame from the camera's source and save it as a JPEG.

    Returns (absolute_path, frame_width, frame_height).
    """
    if source_type != "file":
        # RTSP frame capture needs a live connection/reconnect story that
        # doesn't exist yet -- vision/video/capture.py is local-file-only
        # until FR-24 (M1.6).
        raise FrameCaptureError(
            f"Reference-frame capture only supports source_type='file' for now "
            f"(RTSP is FR-24, deferred to M1.6); got '{source_type}'"
        )

    try:
        with VideoFileCapture(source_url) as cap:
            width, height = cap.resolution
            frame = next(cap.frames(), None)
    except (FileNotFoundError, VideoOpenError) as e:
        raise FrameCaptureError(str(e)) from e

    if frame is None:
        raise FrameCaptureError(f"Source has no readable frames: {source_url}")

    output_path = get_reference_frame_path(camera_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), frame)

    return output_path, width, height
