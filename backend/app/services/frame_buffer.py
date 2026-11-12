# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Thread-safe latest-frame-wins store (FR-18 stream delivery policy).

Holds at most one frame. Every write replaces whatever was stored -- an
older frame is simply dropped, never queued -- so a slow reader always gets
the newest frame available instead of falling behind a growing backlog.

Kept separate from CVWorker's own lock (which guards status/speed records)
so a viewer polling get_frame() never contends with, or blocks on, whatever
the worker's lifecycle/status state is doing.
"""
import threading


class FrameBuffer:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frame: bytes | None = None

    def write(self, frame: bytes) -> None:
        with self._lock:
            self._frame = frame

    def read(self) -> bytes | None:
        with self._lock:
            return self._frame

    def clear(self) -> None:
        with self._lock:
            self._frame = None
