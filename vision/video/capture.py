# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Read frames from a local video file or an RTSP stream.

RTSP sources and reconnection handling are FR-24 (M1.6) -- see
RTSPCapture below.
"""
import logging
import time
from pathlib import Path
from typing import Callable, Iterator
from urllib.parse import urlparse

import cv2
import numpy as np

from vision.config import RTSP_RECONNECT_BACKOFF_CEILING_SECONDS

logger = logging.getLogger(__name__)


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

    def seek(self, frame_number: int) -> None:
        """Position so the next read() returns this 0-based frame. FFmpeg
        decodes forward from the preceding keyframe, so this is exact."""
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)

    def read(self) -> np.ndarray | None:
        """One frame, or None once the file has no more -- same interface
        as RTSPCapture.read(), so CVWorker's processing loop can drive
        either capture type without knowing which one it has."""
        ok, frame = self._cap.read()
        return frame if ok else None

    def release(self) -> None:
        self._cap.release()

    def __enter__(self) -> "VideoFileCapture":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()


class RTSPConnectionError(Exception):
    """Raised when an RTSP stream cannot be opened at all on first connect.

    A stream that dies *after* it was open is handled by
    reconnect_with_backoff() instead of raising -- that one retries
    forever, because a real camera outage can last arbitrarily long and
    giving up isn't this class's call to make.
    """


class RTSPCapture:
    """Opens an RTSP stream; can reconnect it with exponential backoff
    after the stream drops (FR-24).

    Never logs or exposes rtsp_url itself -- only a redacted host:port --
    so credentials embedded in the URL (rtsp://user:pass@host) never reach
    a log line (PRD Section 15.1). This class never sees a
    `credential_ref`, only the already-resolved URL; resolving that
    lookup key into a real URL is the caller's job
    (backend/app/services/worker.py), done in memory, never logged.

    `opener` and `sleep_fn` exist so tests can exercise reconnect/backoff
    against a fake stream instead of a real camera -- they default to the
    real `cv2.VideoCapture` and `time.sleep`.
    """

    def __init__(
        self,
        rtsp_url: str,
        backoff_ceiling_seconds: float = RTSP_RECONNECT_BACKOFF_CEILING_SECONDS,
        opener: Callable[[str], "cv2.VideoCapture"] = cv2.VideoCapture,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.rtsp_url = rtsp_url
        self.backoff_ceiling_seconds = backoff_ceiling_seconds
        self._opener = opener
        self._sleep = sleep_fn

        self._cap = self._opener(self.rtsp_url)
        if not self._cap.isOpened():
            self._cap.release()
            raise RTSPConnectionError(f"Could not open RTSP stream at {self.redacted_host}")

    @property
    def redacted_host(self) -> str:
        parsed = urlparse(self.rtsp_url)
        if not parsed.hostname:
            return "unknown-host"
        return f"{parsed.hostname}:{parsed.port}" if parsed.port else parsed.hostname

    @property
    def fps(self) -> float:
        return self._cap.get(cv2.CAP_PROP_FPS)

    @property
    def resolution(self) -> tuple[int, int]:
        width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        return width, height

    def read(self) -> np.ndarray | None:
        """One frame, or None if this call had nothing -- the caller
        decides whether repeated Nones mean "the stream died, reconnect"."""
        ok, frame = self._cap.read()
        return frame if ok else None

    def reconnect_with_backoff(self, stop_check: Callable[[], bool] = lambda: False) -> bool:
        """FR-24: release the dead connection, then retry, sleeping
        2**(attempt-1) seconds between attempts (capped at
        backoff_ceiling_seconds). Retries forever on its own -- a real
        outage can last arbitrarily long -- unless stop_check() returns
        True, checked before each attempt and again after each sleep, so
        a caller with its own shutdown signal (CVWorker.stop()) isn't
        stuck waiting out a long backoff sleep.

        Returns True once reconnected, False if stop_check() interrupted
        it first. Logs each attempt's number and the redacted host, never
        the URL.
        """
        self._cap.release()
        attempt = 0
        while not stop_check():
            attempt += 1
            sleep_seconds = min(2 ** (attempt - 1), self.backoff_ceiling_seconds)
            logger.warning(
                "RTSP stream at %s down, reconnect attempt %d in %.1fs",
                self.redacted_host, attempt, sleep_seconds,
            )
            self._sleep(sleep_seconds)
            if stop_check():
                return False
            self._cap = self._opener(self.rtsp_url)
            if self._cap.isOpened():
                logger.info(
                    "RTSP stream at %s reconnected after %d attempt(s)",
                    self.redacted_host, attempt,
                )
                return True
            self._cap.release()
        return False

    def release(self) -> None:
        self._cap.release()

    def __enter__(self) -> "RTSPCapture":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()
