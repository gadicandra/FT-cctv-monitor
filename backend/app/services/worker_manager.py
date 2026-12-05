# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""WorkerManager: the API <-> vision/ bridge (FR-22/FR-23).

This is the only class backend/app/api/ may import to reach the CV
pipeline. It does not import from vision/ itself -- only from CVWorker,
which is the one module allowed to do that:

    api/  ->  worker_manager.py  ->  worker.py  ->  vision/

api/ must never skip this chain and import vision/ (or CVWorker's own
dependencies -- ultralytics, cv2, ...) directly; tests/test_boundaries.py
enforces that.
"""
import threading

from backend.app.services.worker import CVWorker


class CameraAlreadyRunningError(Exception):
    """Raised by start_camera() when a camera is already running.

    WorkerManager knows nothing about HTTP -- it is the API layer's job to
    catch this and turn it into a 409 (FR-22).
    """


class WorkerManager:
    """Owns the single running CVWorker for M1 (one camera at a time).

    A worker reference is kept even after its camera has stopped or errored
    on its own (video ended, or the processing loop failed) -- not just
    while start()...stop() are in progress -- so get_status()/get_frame()/
    get_speed_records() can still report the last run's outcome until the
    operator explicitly calls stop_camera() or starts a new run. Only an
    explicit stop_camera() call clears the reference back to "no_camera".
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._worker: CVWorker | None = None

    def start_camera(self, camera_id: int, db_session) -> None:
        """Create and start a CVWorker for this camera ID.

        Rejects (FR-22) only if a worker is genuinely still running --
        a worker left over from a run that already finished or errored on
        its own does not block a new start; it is replaced.
        """
        self._start(camera_id, db_session, recorded=None)

    def start_recorded(self, camera_id: int, video_url: str, recording_start_utc, db_session,
                       recording_name: str | None = None) -> None:
        """PRD §6.10: run this camera's calibration over a recorded video at
        video_url (DISKA WebDAV, credentials already in it, in memory only)
        instead of its own source. Same slot and same 409 rule as a live
        start (FR-34)."""
        try:
            self._start(camera_id, db_session, recorded=(video_url, recording_start_utc, recording_name))
        finally:
            db_session.close()

    def get_recording_start(self):
        """FR-33 start time the current recorded run actually used."""
        worker = self._get_worker()
        return worker.camera_config.get("recording_start_utc") if worker is not None else None

    def current_session_id(self) -> int | None:
        worker = self._get_worker()
        return worker.db_session_id if worker is not None else None

    def _start(self, camera_id: int, db_session, recorded) -> None:
        from backend.app.db.models import Camera, Calibration, ProcessingSession

        with self._lock:
            if self._worker is not None and self._worker.get_status()["status"] == "running":
                raise CameraAlreadyRunningError("A camera is already running; stop it first.")

            camera = db_session.query(Camera).filter(Camera.id == camera_id, Camera.is_deleted == False).first()
            if not camera:
                from fastapi import HTTPException
                raise HTTPException(status_code=404, detail="Camera not found")
            if camera.helmet_portal:
                # A helmet camera has no speed limit and no calibration; it is
                # started through /api/helmet/start (FR-27), never here.
                from fastapi import HTTPException
                raise HTTPException(status_code=409, detail={
                    "reason": "helmet_camera",
                    "message": "This is a helmet camera; start it from the Helmet Violations page",
                })

            calibration = db_session.query(Calibration).filter(
                Calibration.camera_id == camera.id,
                Calibration.is_active == True
            ).first()
            
            if not calibration:
                from backend.app.services.worker import CalibrationError
                raise CalibrationError("No active calibration found for this camera")

            camera_config = {
                "camera_id": camera.id,
                "camera_name": camera.name,
                "source_type": camera.source_type,
                "speed_limit_kmh": camera.speed_limit_kmh,
                "direction_a_label": camera.direction_a_label,
                "direction_b_label": camera.direction_b_label,
                "calibration": {
                    "frame_width": calibration.frame_width,
                    "frame_height": calibration.frame_height,
                    "image_points": calibration.image_points,
                    "world_width_m": calibration.world_width_m,
                    "world_height_m": calibration.world_height_m,
                    "entry_line": calibration.entry_line,
                    "exit_line": calibration.exit_line,
                }
            }
            if recorded is not None:
                camera_config["source_type"] = "webdav"
                camera_config["video_url"], camera_config["recording_start_utc"], camera_config["recording_name"] = recorded
            elif camera.source_type == "rtsp":
                camera_config["source_url"] = camera.source_url
                camera_config["credential_ref"] = camera.credential_ref
            else:
                camera_config["source_videos"] = [camera.source_url]

            worker = CVWorker(camera_config)
            worker.start()  # Raises CalibrationError if FR-06 check fails
            if worker.get_status()["status"] == "error":
                # The source could not be opened; no thread runs, so a
                # session opened now would never be closed. Keep the worker
                # only so get_status() reports the error.
                self._worker = worker
                return

            # If start() succeeds without raising, create processing_session
            proc_session = ProcessingSession(
                camera_id=camera.id,
                calibration_id=calibration.id,
            )
            db_session.add(proc_session)
            db_session.commit()
            db_session.refresh(proc_session)

            worker.set_db_session_id(proc_session.id)
            self._worker = worker

    def stop_camera(self) -> None:
        """Stop the running worker, if any. Idempotent."""
        with self._lock:
            worker = self._worker
            self._worker = None

        if worker is not None:
            # Outside the lock: stop() can block up to its timeout waiting
            # for the processing thread to exit, and must not hold up a
            # concurrent get_status()/get_frame() call for that long.
            worker.stop()

    def get_status(self) -> dict:
        worker = self._get_worker()
        if worker is None:
            return {"status": "no_camera"}
        return worker.get_status()

    def get_frame(self) -> bytes | None:
        worker = self._get_worker()
        if worker is None:
            return None
        return worker.get_frame()

    def get_speed_records(self) -> list[dict]:
        """Speed records for the current/most recent run, already shaped for
        the API: each SpeedRecord's vision-domain fields (track_id, class,
        speed, ...) joined with this camera's own config (direction labels,
        speed limit) to compute is_overspeed and attach
        applied_speed_limit_kmh/zone_distance_m.

        Done here, not in api/records.py -- api/ must never import or know
        the shape of vision.speed.line_crossing.SpeedRecord (FR-23); this is
        the one place allowed to touch both.
        """
        worker = self._get_worker()
        if worker is None:
            return []

        camera_config = worker.camera_config
        direction_labels = {
            "direction_a": camera_config["direction_a_label"],
            "direction_b": camera_config["direction_b_label"],
        }
        speed_limit_kmh = camera_config["speed_limit_kmh"]
        zone_distance_m = worker.get_zone_distance_m()

        return [
            {
                "track_id": record.track_id,
                "vehicle_class": record.vehicle_class,
                "speed_kmh": round(record.speed_kmh, 2),
                "direction": direction_labels[record.direction],
                "entry_frame": record.entry_frame,
                "exit_frame": record.exit_frame,
                "elapsed_seconds": round(record.elapsed_seconds, 2),
                "zone_distance_m": round(zone_distance_m, 2) if zone_distance_m is not None else None,
                "quality_flag": record.status,
                "is_overspeed": record.speed_kmh > speed_limit_kmh,
                "applied_speed_limit_kmh": speed_limit_kmh,
            }
            for record in worker.get_speed_records()
        ]

    def _get_worker(self) -> CVWorker | None:
        with self._lock:
            return self._worker
