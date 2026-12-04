# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""HelmetWorker: one portal camera's helmet-detection loop (FR-27/FR-28).

A sibling of CVWorker (worker.py), deliberately not a subclass or a mode of
it: the speed pipeline's state machine (homography, entry/exit lines,
SpeedEstimator) has nothing in common with this one, and a shared class
would let a change made for one analytic break the other. What IS shared is
the shape -- start()/stop()/get_frame()/get_status(), latest-frame-wins
FrameBuffer, RTSP reconnect with full state reset (FR-24), a thread whose
exceptions become status "error" -- so the API and frontend treat both the
same way.

Like worker.py, this is the only module that imports vision/helmet/.
"""
import datetime
import logging
import os
import threading
import time
from collections import deque
from pathlib import Path

import cv2

from backend.app.services.frame_buffer import FrameBuffer
from backend.app.services.rtsp_credential_service import CredentialResolutionError, resolve_rtsp_url
from vision.config import HELMET_FRAME_STRIDE, MAX_CONSECUTIVE_RTSP_READ_FAILURES
from vision.helmet.detector import HelmetDetector, HelmetViolation
from vision.helmet.zones import ZoneFrameSizeError, check_frame_size, load_portal_zones
from vision.video.annotate import draw_fps_overlay
from vision.video.capture import RTSPCapture, RTSPConnectionError, VideoFileCapture, VideoOpenError

REPO_ROOT = Path(__file__).resolve().parents[3]
# HELMET_MODEL picks the weights file in models/ (e.g. helm-v2.pt). Every
# violation records its model version, taken from the file name, so results
# from different models stay distinguishable after a swap.
DEFAULT_HELMET_MODEL_PATH = REPO_ROOT / "models" / os.environ.get("HELMET_MODEL", "helm-v1.pt")
DEFAULT_HELMET_MODEL_VERSION = DEFAULT_HELMET_MODEL_PATH.stem

FPS_WINDOW = 30
JPEG_QUALITY = 80
# The MJPEG view does not need 4K: halving each side cuts encode time and
# bandwidth by 4x. Evidence is saved from the full-resolution frame.
PREVIEW_SCALE = 0.5

LANE_COLOR = (0, 255, 255)
HELMET_COLOR = (0, 200, 0)
NO_HELMET_COLOR = (0, 0, 255)

logger = logging.getLogger(__name__)

class HelmetZoneError(Exception):
    """Raised by start() when the source frame size does not match the
    portal's zone file (FR-27) -- the API turns this into a 409."""

def _draw(frame, zones, associations):
    import numpy as np
    out = frame.copy()
    for polygon in zones.lanes.values():
        cv2.polylines(out, [np.array(polygon, dtype=np.int32)], True, LANE_COLOR, 3)
    for _, a in associations:
        x1, y1, x2, y2 = (int(v) for v in a["head_box"])
        color = NO_HELMET_COLOR if a["cls"] == 1 else HELMET_COLOR
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 3)
    return out

class HelmetWorker:
    def __init__(self, camera_config: dict, model_path: str | Path = DEFAULT_HELMET_MODEL_PATH,
                 model_version: str = DEFAULT_HELMET_MODEL_VERSION, frame_stride: int = HELMET_FRAME_STRIDE) -> None:
        self.camera_config = camera_config
        self.model_path = Path(model_path)
        self.model_version = model_version
        self.frame_stride = frame_stride

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._capture: VideoFileCapture | RTSPCapture | None = None
        self._frame_buffer = FrameBuffer()
        self._status = "stopped"
        self._error_message: str | None = None
        self._fps = 0.0
        self._frames_processed = 0
        self._violations_count = 0
        self._db_session_id: int | None = None

    def start(self) -> None:
        """Open the source, check its frame size against the zones, launch
        the thread. Raises HelmetZoneError on a size mismatch; any other
        failure is reported through get_status(), same as CVWorker."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._error_message = None
            self._frame_buffer.clear()
            self._frames_processed = 0
            self._violations_count = 0
            self._fps = 0.0
            self._db_session_id = None

            zones = load_portal_zones(self.camera_config["helmet_portal"])
            try:
                self._capture = self._open_capture()
            except (FileNotFoundError, VideoOpenError, RTSPConnectionError, CredentialResolutionError) as exc:
                self._status = "error"
                self._error_message = str(exc)
                return
            try:
                check_frame_size(zones, *self._capture.resolution)
            except ZoneFrameSizeError as exc:
                self._capture.release()
                self._capture = None
                raise HelmetZoneError(str(exc)) from exc

            self._status = "running"
            self._thread = threading.Thread(
                target=self._run, args=(zones,), daemon=True,
                name=f"helmet-worker-{self.camera_config.get('camera_name', 'camera')}",
            )
            self._thread.start()

    def set_db_session_id(self, session_id: int) -> None:
        with self._lock:
            self._db_session_id = session_id

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)
        with self._lock:
            if self._capture is not None:
                self._capture.release()
                self._capture = None
            if self._status == "running":
                self._status = "stopped"
            self._thread = None

    def get_frame(self) -> bytes | None:
        return self._frame_buffer.read()

    def get_status(self) -> dict:
        with self._lock:
            return {
                "status": self._status,
                "camera_id": self.camera_config.get("camera_id"),
                "camera_name": self.camera_config.get("camera_name"),
                "portal": self.camera_config.get("helmet_portal"),
                "model_version": self.model_version,
                "fps": round(self._fps, 2),
                "frames_processed": self._frames_processed,
                "violations_count": self._violations_count,
                "error_message": self._error_message,
            }

    def _open_capture(self):
        if self.camera_config.get("source_type") == "rtsp":
            url = resolve_rtsp_url(self.camera_config["source_url"], self.camera_config.get("credential_ref"))
            return RTSPCapture(url)
        return VideoFileCapture(REPO_ROOT / self.camera_config["source_videos"][0])

    def _run(self, zones) -> None:
        try:
            self._process_loop(zones)
        except Exception as exc:  # noqa: BLE001 -- last line of defence, same as CVWorker._run
            logger.exception("HelmetWorker processing loop failed")
            with self._lock:
                self._status = "error"
                self._error_message = str(exc)
        finally:
            with self._lock:
                if self._capture is not None:
                    self._capture.release()
                    self._capture = None
                stopped_during_rtsp_outage = self._status == "error" and self._stop_event.is_set()
                if self._status == "running" or stopped_during_rtsp_outage:
                    self._status = "stopped"
            self._update_session_on_stop()

    def _process_loop(self, zones) -> None:
        capture = self._capture
        is_rtsp = self.camera_config.get("source_type") == "rtsp"
        detector = HelmetDetector(self.model_path, zones)
        durations: deque[float] = deque(maxlen=FPS_WINDOW)
        frame_index = 0
        consecutive_failures = 0

        while not self._stop_event.is_set():
            t0 = time.perf_counter()
            frame = capture.read()
            if frame is None:
                if not is_rtsp:
                    for v in detector.flush():
                        self._persist(v)
                    return
                consecutive_failures += 1
                if consecutive_failures < MAX_CONSECUTIVE_RTSP_READ_FAILURES:
                    continue
                # FR-24: track IDs cannot be trusted across a gap. Open tracks
                # are discarded, not flushed -- judging a rider on half a
                # passage that spans an outage is exactly the record FR-24
                # forbids.
                with self._lock:
                    self._status = "error"
                    self._error_message = "RTSP stream lost; reconnecting"
                if not capture.reconnect_with_backoff(stop_check=self._stop_event.is_set):
                    return
                with self._lock:
                    self._status = "running"
                    self._error_message = None
                detector = HelmetDetector(self.model_path, zones)
                consecutive_failures = 0
                continue

            consecutive_failures = 0
            frame_index += 1
            if frame_index % self.frame_stride:
                continue

            violations, associations = detector.process(frame, frame_index)
            for v in violations:
                self._persist(v)

            annotated = _draw(frame, zones, associations)
            preview = cv2.resize(annotated, None, fx=PREVIEW_SCALE, fy=PREVIEW_SCALE, interpolation=cv2.INTER_AREA)
            durations.append(time.perf_counter() - t0)
            total = sum(durations)
            fps = len(durations) / total if total > 0 else 0.0
            draw_fps_overlay(preview, capture.fps / self.frame_stride, fps)
            ok, jpeg = cv2.imencode(".jpg", preview, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
            if ok:
                self._frame_buffer.write(jpeg.tobytes())
            with self._lock:
                self._frames_processed += 1
                self._fps = fps

    def _persist(self, violation: HelmetViolation) -> None:
        with self._lock:
            self._violations_count += 1
            session_id = self._db_session_id
        if session_id is None:
            return

        from backend.app.db.database import SessionLocal
        from backend.app.db.models import HelmetViolation as DBHelmetViolation
        from backend.app.services.helmet_evidence_service import save_helmet_evidence

        # FR-29: evidence failure returns None paths, never raises -- the
        # record is written regardless.
        paths = save_helmet_evidence(session_id, violation.track_key, violation.frame,
                                     violation.head_box, violation.moto_box)
        db = SessionLocal()
        try:
            db.add(DBHelmetViolation(
                camera_id=self.camera_config["camera_id"],
                session_id=session_id,
                moto_track_id=violation.track_key[0],
                rider_track_id=violation.track_key[1],
                lane=violation.lane,
                role=violation.role,
                detection_confidence=violation.confidence,
                vote_ratio=violation.vote_ratio,
                n_frames=violation.n_frames,
                model_version=self.model_version,
                # Server clock at judging time (UTC). The track ended up to
                # HELMET_LOST_AFTER_FRAMES processed frames before this; for a
                # file source it is processing time, not video time -- same
                # caveat as speed_records.exit_timestamp.
                captured_at=datetime.datetime.utcnow(),
                head_path=paths["head"],
                subject_path=paths["subject"],
                context_path=paths["context"],
            ))
            db.commit()
        except Exception:
            logger.exception("Failed to persist helmet violation")
        finally:
            db.close()

    def _update_session_on_stop(self) -> None:
        with self._lock:
            session_id, status, error = self._db_session_id, self._status, self._error_message
            frames, fps = self._frames_processed, self._fps
        if session_id is None:
            return
        from backend.app.db.database import SessionLocal
        from backend.app.db.models import HelmetSession
        db = SessionLocal()
        try:
            rec = db.query(HelmetSession).filter(HelmetSession.id == session_id).first()
            if rec:
                rec.stopped_at = datetime.datetime.utcnow()
                rec.stop_reason = error if status == "error" else "stopped"
                rec.frames_processed = frames
                rec.avg_fps = fps
                db.commit()
        finally:
            db.close()
