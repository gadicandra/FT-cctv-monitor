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

    def start_camera(self, camera_config: dict, db_session) -> None:
        """Create and start a CVWorker for this config.

        Rejects (FR-22) only if a worker is genuinely still running --
        a worker left over from a run that already finished or errored on
        its own does not block a new start; it is replaced.
        """
        from backend.app.db.models import Camera, Calibration, ProcessingSession

        with self._lock:
            if self._worker is not None and self._worker.get_status()["status"] == "running":
                raise CameraAlreadyRunningError("A camera is already running; stop it first.")

            # Upsert Camera based on config (mocking FR-01 for M1)
            camera_name = camera_config.get("camera_name", "camera")
            camera = db_session.query(Camera).filter(Camera.name == camera_name).first()
            if not camera:
                camera = Camera(
                    name=camera_name,
                    source_type="file",
                    source_url=camera_config.get("source_videos", [""])[0],
                    speed_limit_kmh=camera_config.get("speed_limit_kmh"),
                    direction_a_label=camera_config.get("direction_a_label"),
                    direction_b_label=camera_config.get("direction_b_label"),
                )
                db_session.add(camera)
                db_session.commit()
                db_session.refresh(camera)

            # Upsert Calibration
            cal_data = camera_config.get("calibration", {})
            calibration = db_session.query(Calibration).filter(
                Calibration.camera_id == camera.id,
                Calibration.is_active == True
            ).first()
            
            if not calibration:
                calibration = Calibration(
                    camera_id=camera.id,
                    version=1,
                    image_points=cal_data.get("image_points"),
                    world_width_m=cal_data.get("world_width_m"),
                    world_height_m=cal_data.get("world_height_m"),
                    entry_line=cal_data.get("entry_line"),
                    exit_line=cal_data.get("exit_line"),
                    is_active=True
                )
                db_session.add(calibration)
                db_session.commit()
                db_session.refresh(calibration)

            worker = CVWorker(camera_config)
            worker.start()  # Raises CalibrationError if FR-06 check fails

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
