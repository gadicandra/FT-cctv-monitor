"""Read frames from a local video file.

RTSP sources and reconnection handling are out of scope until M2 (FR-24).
This module is local-file-only for now.
"""
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np


class VideoOpenError(Exception):
    """Raised when a video file exists but OpenCV cannot open or decode it."""


class VideoFileCapture:
    """Opens a local video file and yields its frames one at a time."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

        if not self.path.exists():
            raise FileNotFoundError(f"Video file not found: {self.path}")
        if not self.path.is_file():
            raise FileNotFoundError(f"Path exists but is not a file: {self.path}")

        self._cap = cv2.VideoCapture(str(self.path))
        if not self._cap.isOpened():
            self._cap.release()
            raise VideoOpenError(
                f"OpenCV could not open this file, likely an unsupported codec "
                f"or a corrupt file: {self.path}"
            )

    @property
    def fps(self) -> float:
        return self._cap.get(cv2.CAP_PROP_FPS)

    @property
    def resolution(self) -> tuple[int, int]:
        width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        return width, height

    @property
    def frame_count(self) -> int:
        return int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))

    def frames(self) -> Iterator[np.ndarray]:
        """Yield frames in order until the video ends."""
        while True:
            ok, frame = self._cap.read()
            if not ok:
                return
            yield frame

    def release(self) -> None:
        self._cap.release()

    def __enter__(self) -> "VideoFileCapture":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()
