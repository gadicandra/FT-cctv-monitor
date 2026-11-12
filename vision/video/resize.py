# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Fit a larger source to the frame size its calibration was drawn on.

A camera's 4K main stream or export and its 1280x720 substream show the same
view; the speed calibration may have been drawn on either. Scaling every frame down keeps the
calibration's pixel geometry valid without re-drawing it per resolution.
"""
import cv2
import numpy as np

class FrameSizeMismatchError(Exception):
    """The source cannot be mapped onto the calibration's frame."""

# Aspect ratios within this are the same frame (3840x2160 vs 1280x720 is
# exact; real encoders sometimes pad to 1088 lines).
ASPECT_TOLERANCE = 0.01

def check_scalable(source: tuple[int, int], target: tuple[int, int]) -> bool:
    """True if the source must be scaled down to target, False if it already
    is target. Raises FrameSizeMismatchError if it cannot be mapped at all --
    a different aspect ratio means a different crop, and the calibration's
    lines would land on the wrong part of the road."""
    (sw, sh), (tw, th) = source, target
    if (sw, sh) == (tw, th):
        return False
    if sw < tw or sh < th:
        raise FrameSizeMismatchError(f"source {sw}x{sh} is smaller than the calibration frame {tw}x{th}")
    if abs(sw / sh - tw / th) > ASPECT_TOLERANCE:
        raise FrameSizeMismatchError(f"source {sw}x{sh} has a different aspect ratio than the calibration frame {tw}x{th}")
    return True

def fit_frame(frame: np.ndarray, target: tuple[int, int]) -> np.ndarray:
    # INTER_AREA: the right filter for shrinking (averages, no aliasing on
    # far-field vehicles, which are only a few pixels tall at 720p).
    return cv2.resize(frame, target, interpolation=cv2.INTER_AREA)
