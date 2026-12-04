# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""CVWorker: owns one camera's long-lived processing loop (FR-22/FR-23).

This is the only module under backend/ allowed to import from vision/ --
everything under backend/app/api/ must go through worker_manager.py, which
in turn talks to CVWorker. CVWorker itself knows nothing about HTTP.

Reuses the same detect -> track -> speed-estimate -> annotate pipeline as
scripts/run_speed.py, but as a start/stop-able background thread instead of
a run-to-completion script.

Known simplification vs. the offline pipeline: scripts/run_speed.py's
find_ghost_track_ids() pre-scans an entire video to exclude parked/flicker
tracks by total displacement before speed estimation starts. That requires
seeing a track's whole lifetime in advance, which a live/streaming worker
fundamentally cannot do -- there is no "later" to look ahead into. Ghost-track
filtering is intentionally not reproduced here; it stays a batch-evaluation
technique (see CLAUDE.md's "Known issues" on ghost tracks).
"""
import datetime
import logging
import threading
import time
from collections import deque
from pathlib import Path

import cv2

from backend.app.services.frame_buffer import FrameBuffer
from backend.app.services.recording_name import anchored_start_utc
from backend.app.services.rtsp_credential_service import CredentialResolutionError, resolve_rtsp_url
from vision.calibration.homography import compute_homography, compute_zone_distance
from vision.config import (
    DEFAULT_INFERENCE_SIZE,
    MAX_CONSECUTIVE_RTSP_READ_FAILURES,
    REPROJECTION_ERROR_THRESHOLD_PX,
    TRACKING_TRAIL_LENGTH,
)
from vision.speed.line_crossing import SpeedEstimator, SpeedRecord
from vision.tracking.tracker import VehicleTracker
from vision.video.annotate import annotate_tracking_frame, draw_fps_overlay, draw_speed_label, draw_zone_overlay
from vision.video.capture import RTSPCapture, RTSPConnectionError, VideoFileCapture, VideoOpenError
from vision.video.resize import FrameSizeMismatchError, check_scalable, fit_frame

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "yolo11n.pt"

# Rolling window for the processing-FPS readout in get_status(), same
# convention as scripts/run_speed.py's PROCESSING_FPS_WINDOW.
FPS_WINDOW = 30
JPEG_QUALITY = 80

# FR-31: a remote video that stops this many frames (or 1%) short of its
# declared frame count was cut off by the network, not finished. A small
# shortfall is normal -- OpenCV and the container's nb_frames often disagree
# by a frame or two at the end.
SHORT_READ_TOLERANCE_FRAMES = 48
# A DISKA read that drops mid-video is reopened and resumed at the next
# frame (exact seek), so an hour of processing is not lost to one dropped
# connection. Each reopen itself retries the connect (VideoFileCapture).
REMOTE_RESUME_ATTEMPTS = 5

logger = logging.getLogger(__name__)


class CalibrationError(Exception):
    """Raised when a camera config's calibration fails the FR-06 reprojection check."""


class CVWorker:
    """Owns one camera's capture handle, tracker state, and processing thread.

    All mutable state read by another thread (get_frame/get_status/
    get_speed_records/get_zone_distance_m) is guarded by self._lock. The
    processing loop itself only holds the lock for the brief moment it
    publishes a new frame/record/status, never while decoding or running
    inference.
    """

    def __init__(
        self,
        camera_config: dict,
        model_path: str | Path = DEFAULT_MODEL_PATH,
        inference_size: int = DEFAULT_INFERENCE_SIZE,
    ) -> None:
        self.camera_config = camera_config
        self.model_path = Path(model_path)
        self.inference_size = inference_size

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._capture: VideoFileCapture | RTSPCapture | None = None

        self._frame_buffer = FrameBuffer()
        self._db_session_id: int | None = None
        self._speed_records: list[SpeedRecord] = []
        self._status = "stopped"
        self._error_message: str | None = None
        self._fps = 0.0
        self._frames_processed = 0
        self._zone_distance_m: float | None = None
        # FR-32: calibration frame size to scale each frame to, or None.
        self._fit_target: tuple[int, int] | None = None
        self._video_fps = 0.0
        self._frame_count = 0
        # True once a file source was read to its real end (FR-31) -- the
        # DISKA batch runner uploads results only for completed runs.
        self._completed = False

    def start(self) -> None:
        """Validate calibration, open the video source, and launch the
        processing thread. Returns immediately -- detection/tracking model
        loading and frame processing all happen inside the thread, not here.

        A no-op if already running. Failure (bad calibration, missing/
        corrupt video file) is reported through get_status(), not raised --
        callers should check get_status() after calling start().
        """
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return

            self._stop_event.clear()
            self._error_message = None
            self._frame_buffer.clear()
            self._speed_records = []
            self._frames_processed = 0
            self._fps = 0.0
            self._zone_distance_m = None
            self._db_session_id = None
            self._fit_target = None
            self._completed = False
            self._frame_count = 0

            # Calibration error is raised directly so the API can catch it
            # and return 409 before creating a processing_sessions DB record.
            geometry = self._load_calibration()
            self._zone_distance_m = geometry[3]

            try:
                self._capture = self._open_capture()
                self._fit_target = self._frame_fit_target(self._capture)
            except (
                FileNotFoundError, VideoOpenError, RTSPConnectionError, CredentialResolutionError, FrameSizeMismatchError,
            ) as exc:
                if self._capture is not None:
                    self._capture.release()
                    self._capture = None
                self._status = "error"
                self._error_message = str(exc)
                return
            if not isinstance(self._capture, RTSPCapture):
                self._frame_count = self._capture.frame_count
                name = self.camera_config.get("recording_name")
                fps = self._capture.fps
                if name and self._frame_count > 0 and fps > 0:
                    # FR-33: Protect exports carry pre-roll; anchor on the
                    # exact end time now that the real duration is known.
                    self.camera_config["recording_start_utc"] = anchored_start_utc(name, self._frame_count / fps)

            self._status = "running"
            self._thread = threading.Thread(
                target=self._run,
                args=(geometry,),
                daemon=True,
                name=f"cv-worker-{self.camera_config.get('camera_name', 'camera')}",
            )
            self._thread.start()

    def set_db_session_id(self, session_id: int) -> None:
        """Store the DB session ID for persisting records and updating status."""
        with self._lock:
            self._db_session_id = session_id

    def stop(self, timeout: float = 5.0) -> None:
        """Signal the processing thread to stop, wait for it, and release the
        video capture. Idempotent -- safe to call any number of times,
        including when start() was never called or already failed."""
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
        """Latest annotated frame as JPEG bytes, or None if none is available
        yet. Latest-frame-wins: this is always the newest frame produced,
        never a queue."""
        return self._frame_buffer.read()

    def get_status(self) -> dict:
        with self._lock:
            return {
                "status": self._status,
                "camera_id": self.camera_config.get("camera_id"),
                "camera_name": self.camera_config.get("camera_name"),
                "fps": round(self._fps, 2),
                "frames_processed": self._frames_processed,
                "speed_records_count": len(self._speed_records),
                "error_message": self._error_message,
                "frame_count": self._frame_count,
                "completed": self._completed,
            }

    def get_speed_records(self) -> list[SpeedRecord]:
        with self._lock:
            return list(self._speed_records)

    @property
    def db_session_id(self) -> int | None:
        with self._lock:
            return self._db_session_id

    def get_zone_distance_m(self) -> float | None:
        """The zone distance (FR-08) this run's speed records were computed
        against, or None before calibration has succeeded for a run."""
        with self._lock:
            return self._zone_distance_m

    def _open_capture(self) -> "VideoFileCapture | RTSPCapture":
        """Open this camera's video source. Raises FileNotFoundError/
        VideoOpenError (file) or RTSPConnectionError/CredentialResolutionError
        (rtsp) on failure -- start() turns any of those into status "error"
        rather than letting them propagate."""
        source_type = self.camera_config.get("source_type", "file")
        if source_type == "rtsp":
            resolved_url = resolve_rtsp_url(
                self.camera_config["source_url"], self.camera_config.get("credential_ref")
            )
            return RTSPCapture(resolved_url)
        if source_type == "webdav":
            # FR-31: an in-memory URL with the app password filled in --
            # VideoFileCapture never logs it, only host + file name.
            return VideoFileCapture(self.camera_config["video_url"])

        video_path = REPO_ROOT / self.camera_config["source_videos"][0]
        return VideoFileCapture(video_path)

    def _frame_fit_target(self, capture) -> tuple[int, int] | None:
        """FR-32: the calibration's frame size if this source must be scaled
        down to it, None if it already matches or the calibration never
        recorded its frame size (older calibrations). Raises
        FrameSizeMismatchError when the source cannot be mapped onto it."""
        calibration = self.camera_config["calibration"]
        target = (calibration.get("frame_width"), calibration.get("frame_height"))
        if not all(target):
            return None
        return target if check_scalable(capture.resolution, target) else None

    def _resume_remote(self, frames_read: int, attempt: int) -> bool:
        """A remote file that stopped short: reopen it and seek to the next
        frame. True if reading can go on; False if it truly ended, was
        stopped, or every attempt failed (the caller then reports it)."""
        capture = self._capture
        expected = capture.frame_count
        tolerance = max(SHORT_READ_TOLERANCE_FRAMES, expected * 0.01)
        if not getattr(capture, "is_url", False) or expected <= 0 or frames_read >= expected - tolerance:
            return False
        if attempt >= REMOTE_RESUME_ATTEMPTS or self._stop_event.is_set():
            return False
        logger.warning("Remote video dropped at frame %d of %d; resuming (attempt %d/%d)",
                       frames_read, expected, attempt + 1, REMOTE_RESUME_ATTEMPTS)
        self._stop_event.wait(min(2 ** attempt, 30))
        if self._stop_event.is_set():
            return False
        try:
            fresh = VideoFileCapture(self.camera_config["video_url"])
        except VideoOpenError:
            return self._resume_remote(frames_read, attempt + 1)
        fresh.seek(frames_read)
        with self._lock:
            capture.release()
            self._capture = fresh
        return True

    def _finish_file(self, capture, frames_read: int) -> None:
        """End of a file source. For a remote file, a read that stops well
        short of the declared frame count is a dropped connection (FR-31),
        reported as an error so its partial results are never uploaded."""
        expected = capture.frame_count
        tolerance = max(SHORT_READ_TOLERANCE_FRAMES, expected * 0.01)
        cut_short = getattr(capture, "is_url", False) and expected > 0 and frames_read < expected - tolerance
        with self._lock:
            if cut_short:
                self._status = "error"
                self._error_message = f"remote video ended early: {frames_read} of {expected} frames read"
            else:
                self._completed = True

    def _load_calibration(self) -> tuple:
        """Same FR-06 reprojection check as scripts/run_speed.py's
        load_calibration() -- a worker must not silently process a camera
        whose calibration doesn't round-trip."""
        calibration = self.camera_config["calibration"]
        image_points = [tuple(p) for p in calibration["image_points"]]
        entry_line = (tuple(calibration["entry_line"][0]), tuple(calibration["entry_line"][1]))
        exit_line = (tuple(calibration["exit_line"][0]), tuple(calibration["exit_line"][1]))

        homography, reprojection_errors_px = compute_homography(
            image_points, calibration["world_width_m"], calibration["world_height_m"]
        )
        for point, error in zip(image_points, reprojection_errors_px):
            if error >= REPROJECTION_ERROR_THRESHOLD_PX:
                raise CalibrationError(
                    f"Calibration REJECTED (FR-06): point {point} reprojection error "
                    f"{error:.4f}px >= {REPROJECTION_ERROR_THRESHOLD_PX}px"
                )

        zone_distance_m = compute_zone_distance(entry_line, exit_line, homography)
        return image_points, entry_line, exit_line, zone_distance_m

    def _run(self, geometry: tuple) -> None:
        """Thread entry point. Any exception from the processing loop is
        caught here -- it must never propagate and kill the thread silently,
        leaving get_status() stuck reporting "running" forever."""
        try:
            self._process_loop(geometry)
        except Exception as exc:  # noqa: BLE001 -- last line of defence, see docstring
            logger.exception("CVWorker processing loop failed")
            with self._lock:
                self._status = "error"
                self._error_message = str(exc)
        finally:
            with self._lock:
                if self._capture is not None:
                    self._capture.release()
                    self._capture = None
                # Also covers stop() landing while an RTSP outage had
                # status at "error" mid-reconnect -- that's a deliberate
                # stop, not an unrecovered failure, and must not leave
                # get_status() reporting "error" forever afterward.
                stopped_during_rtsp_outage = self._status == "error" and self._stop_event.is_set()
                if self._status == "running" or stopped_during_rtsp_outage:
                    self._status = "stopped"
            self._update_session_on_stop()

    def _update_session_on_stop(self) -> None:
        with self._lock:
            db_session_id = self._db_session_id
            status = self._status
            error_message = self._error_message
            frames_processed = self._frames_processed
            fps = self._fps
            completed = self._completed

        if db_session_id is None:
            return
            
        from backend.app.db.database import SessionLocal
        from backend.app.db.models import ProcessingSession
        import datetime
        db = SessionLocal()
        try:
            session_rec = db.query(ProcessingSession).filter(ProcessingSession.id == db_session_id).first()
            if session_rec:
                session_rec.stopped_at = datetime.datetime.utcnow()
                session_rec.stop_reason = (
                    error_message if status == "error" else "completed" if completed else "stopped"
                )
                session_rec.frames_processed = frames_processed
                session_rec.avg_fps = fps
                db.commit()
        finally:
            db.close()

    def _persist_speed_record(self, record: SpeedRecord, annotated_frame=None) -> None:
        with self._lock:
            db_session_id = self._db_session_id
            zone_distance_m = self._zone_distance_m

        if db_session_id is None:
            return

        from backend.app.db.database import SessionLocal
        from backend.app.db.models import SpeedRecord as DBSpeedRecord, ProcessingSession
        from backend.app.services.snapshot_service import save_snapshot
        db = SessionLocal()
        try:
            session_rec = db.query(ProcessingSession).filter(ProcessingSession.id == db_session_id).first()
            if not session_rec:
                return

            speed_limit_kmh = self.camera_config["speed_limit_kmh"]
            direction_labels = {
                "direction_a": self.camera_config["direction_a_label"],
                "direction_b": self.camera_config["direction_b_label"],
            }
            is_overspeed = record.speed_kmh > speed_limit_kmh

            # Wall-clock time the crossing completed, as naive UTC (same
            # convention as created_at). Entry is back-computed from the
            # record's own elapsed time so the two always agree. For a file
            # source this is processing time, not video time -- only
            # meaningful for a live camera.
            recording_start = self.camera_config.get("recording_start_utc")
            if recording_start is not None:
                # FR-33: a recorded video -- stamp the record with when it
                # happened in the footage, not when it was processed.
                first, last = sorted((record.entry_frame, record.exit_frame))
                entry_timestamp = recording_start + datetime.timedelta(seconds=first / self._video_fps)
                exit_timestamp = recording_start + datetime.timedelta(seconds=last / self._video_fps)
            else:
                exit_timestamp = datetime.datetime.utcnow()
                entry_timestamp = exit_timestamp - datetime.timedelta(seconds=record.elapsed_seconds)

            # FR-16: only overspeed events get a snapshot. A storage failure
            # (returns None) must never block the speed record itself.
            snapshot_path = None
            if is_overspeed and annotated_frame is not None:
                snapshot_path = save_snapshot(session_rec.id, record.track_id, annotated_frame)

            db_record = DBSpeedRecord(
                camera_id=session_rec.camera_id,
                session_id=session_rec.id,
                calibration_id=session_rec.calibration_id,
                track_id=record.track_id,
                vehicle_class=record.vehicle_class,
                speed_kmh=record.speed_kmh,
                direction=direction_labels[record.direction],
                entry_timestamp=entry_timestamp,
                exit_timestamp=exit_timestamp,
                elapsed_seconds=record.elapsed_seconds,
                zone_distance_m=zone_distance_m,
                applied_speed_limit_kmh=speed_limit_kmh,
                is_overspeed=is_overspeed,
                snapshot_path=snapshot_path,
                quality_flag=record.status
            )
            db.add(db_record)
            db.commit()
        except Exception:
            logger.exception("Failed to persist speed record")
        finally:
            db.close()

    def _process_loop(self, geometry: tuple) -> None:
        image_points, entry_line, exit_line, zone_distance_m = geometry
        capture = self._capture
        is_rtsp = self.camera_config.get("source_type") == "rtsp"
        video_fps = capture.fps
        self._video_fps = video_fps
        fit_target = self._fit_target

        tracker = VehicleTracker(self.model_path, self.inference_size)
        speed_estimator = SpeedEstimator(entry_line, exit_line, zone_distance_m, video_fps)

        trails: dict[int, deque] = {}
        completed_by_track_id: dict[int, SpeedRecord] = {}
        frame_durations: deque[float] = deque(maxlen=FPS_WINDOW)
        frame_index = 0
        consecutive_read_failures = 0
        resume_attempts = 0

        while True:
            if self._stop_event.is_set():
                return
            frame_start = time.perf_counter()

            frame = capture.read()
            if frame is None:
                if not is_rtsp:
                    if self._resume_remote(frame_index, resume_attempts):
                        resume_attempts += 1
                        capture = self._capture
                        continue
                    self._finish_file(self._capture, frame_index)
                    return

                consecutive_read_failures += 1
                if consecutive_read_failures < MAX_CONSECUTIVE_RTSP_READ_FAILURES:
                    continue  # likely one dropped network packet, not a real outage

                # FR-24: the stream is genuinely down. Reconnect, resetting
                # every piece of in-flight state -- track IDs from before
                # the gap cannot be trusted after it, so a stale
                # SpeedEstimator/tracker could otherwise emit a record
                # that silently spans the outage.
                with self._lock:
                    self._status = "error"
                    self._error_message = "RTSP stream lost; reconnecting"
                reconnected = capture.reconnect_with_backoff(stop_check=self._stop_event.is_set)
                if not reconnected:
                    return  # stop() was called while waiting to reconnect

                with self._lock:
                    self._status = "running"
                    self._error_message = None
                video_fps = capture.fps
                self._video_fps = video_fps
                tracker = VehicleTracker(self.model_path, self.inference_size)
                speed_estimator = SpeedEstimator(entry_line, exit_line, zone_distance_m, video_fps)
                trails = {}
                completed_by_track_id = {}
                consecutive_read_failures = 0
                continue

            consecutive_read_failures = 0
            resume_attempts = 0  # the budget is per drop, not per video
            if fit_target is not None:
                frame = fit_frame(frame, fit_target)
            tracked_vehicles = tracker.track(frame)
            newly_completed_records: list[SpeedRecord] = []
            for vehicle in tracked_vehicles:
                trail = trails.setdefault(vehicle.track_id, deque(maxlen=TRACKING_TRAIL_LENGTH))
                trail.append(vehicle.ground_contact_point)

                record = speed_estimator.update(
                    vehicle.track_id, vehicle.ground_contact_point, frame_index,
                    vehicle_class=vehicle.class_name, confidence=vehicle.confidence,
                )
                if record is not None:
                    completed_by_track_id[vehicle.track_id] = record
                    with self._lock:
                        self._speed_records.append(record)
                    newly_completed_records.append(record)

            annotated = annotate_tracking_frame(frame, tracked_vehicles, trails)
            draw_zone_overlay(annotated, image_points, entry_line, exit_line)
            for vehicle in tracked_vehicles:
                record = completed_by_track_id.get(vehicle.track_id)
                if record is not None:
                    draw_speed_label(
                        annotated, vehicle.box, f"{record.speed_kmh:.1f} km/h",
                        implausible=(record.status == "implausible"),
                    )

            # Persisted only once the frame is fully annotated -- FR-16's
            # overspeed snapshot is the frame as an operator would actually
            # see it, speed label included, not the bare detection frame.
            for record in newly_completed_records:
                self._persist_speed_record(record, annotated_frame=annotated)

            frame_durations.append(time.perf_counter() - frame_start)
            window_total = sum(frame_durations)
            processing_fps = len(frame_durations) / window_total if window_total > 0 else 0.0
            draw_fps_overlay(annotated, video_fps, processing_fps)

            # JPEG bytes, not the numpy array (see module docstring / design
            # rules): every viewer reads the same already-encoded buffer
            # instead of each request re-encoding it.
            ok, jpeg_buffer = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
            if ok:
                self._frame_buffer.write(jpeg_buffer.tobytes())
            with self._lock:
                self._frames_processed = frame_index + 1
                self._fps = processing_fps

            frame_index += 1
