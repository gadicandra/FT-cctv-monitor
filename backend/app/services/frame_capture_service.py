# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Bridge for FR-05 reference-frame capture.

backend/app/api/ must never import vision/ directly (FR-23) -- this module
is that bridge, the same role calibration_service.py and
CVWorker._load_calibration() play elsewhere.
"""
from pathlib import Path

import cv2

from backend.app.services.rtsp_credential_service import CredentialResolutionError, resolve_rtsp_url
from vision.video.capture import RTSPCapture, RTSPConnectionError, VideoFileCapture, VideoOpenError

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


def _read_one_frame(source_type: str, source_url: str, credential_ref: str | None):
    """Returns (frame, width, height). Raises FrameCaptureError on any
    failure -- never leaks a resolved RTSP URL (with its credential
    filled in) into the error message, only the safe, placeholder-only
    source_url template."""
    if source_type == "file":
        try:
            with VideoFileCapture(source_url) as cap:
                width, height = cap.resolution
                frame = next(cap.frames(), None)
        except (FileNotFoundError, VideoOpenError) as e:
            raise FrameCaptureError(str(e)) from e
        return frame, width, height

    if source_type == "rtsp":
        try:
            resolved_url = resolve_rtsp_url(source_url, credential_ref)
        except CredentialResolutionError as e:
            raise FrameCaptureError(str(e)) from e

        try:
            cap = RTSPCapture(resolved_url)
        except RTSPConnectionError as e:
            raise FrameCaptureError(str(e)) from e
        try:
            width, height = cap.resolution
            frame = cap.read()
        finally:
            cap.release()
        return frame, width, height

    raise FrameCaptureError(f"Unknown source_type: {source_type!r}")


def capture_reference_frame(
    camera_id: int, source_type: str, source_url: str, credential_ref: str | None = None
) -> tuple[Path, int, int]:
    """Grab one frame from the camera's source and save it as a JPEG.

    Returns (absolute_path, frame_width, frame_height).
    """
    frame, width, height = _read_one_frame(source_type, source_url, credential_ref)

    if frame is None:
        raise FrameCaptureError(f"Source has no readable frames: {source_url}")

    output_path = get_reference_frame_path(camera_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), frame)

    return output_path, width, height
