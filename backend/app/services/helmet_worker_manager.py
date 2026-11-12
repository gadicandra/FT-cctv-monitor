# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""HelmetWorkerManager: the API <-> vision/helmet bridge (FR-23, FR-27).

Same chain as the speed side, kept separate so each analytic has its own
"one camera at a time" slot -- a helmet camera and a speed camera can run at
the same moment without one's start/stop touching the other:

    api/helmet.py -> helmet_worker_manager.py -> helmet_worker.py -> vision/helmet/
"""
import threading

from backend.app.services.helmet_worker import HelmetWorker

class HelmetCameraAlreadyRunningError(Exception):
    """A helmet camera is already running (FR-22 applied to FR-27)."""

class NotAHelmetCameraError(Exception):
    """The camera row has no helmet_portal -- it is a speed camera."""

class HelmetWorkerManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._worker: HelmetWorker | None = None

    def start_camera(self, camera_id: int, db_session) -> None:
        """Raises HelmetCameraAlreadyRunningError, NotAHelmetCameraError,
        helmet_worker.HelmetZoneError, or a 404 HTTPException for a missing
        camera -- the same mix worker_manager.start_camera() uses."""
        from fastapi import HTTPException

        from backend.app.db.models import Camera, HelmetSession

        with self._lock:
            if self._worker is not None and self._worker.get_status()["status"] == "running":
                raise HelmetCameraAlreadyRunningError("A helmet camera is already running; stop it first.")

            camera = db_session.query(Camera).filter(Camera.id == camera_id, Camera.is_deleted == False).first()
            if not camera:
                raise HTTPException(status_code=404, detail="Camera not found")
            if not camera.helmet_portal:
                raise NotAHelmetCameraError(f"Camera {camera_id} is not a helmet camera")

            config = {
                "camera_id": camera.id,
                "camera_name": camera.name,
                "source_type": camera.source_type,
                "helmet_portal": camera.helmet_portal,
            }
            if camera.source_type == "rtsp":
                config["source_url"] = camera.source_url
                config["credential_ref"] = camera.credential_ref
            else:
                config["source_videos"] = [camera.source_url]

            worker = HelmetWorker(config)
            worker.start()  # raises HelmetZoneError before any session row exists

            session = HelmetSession(camera_id=camera.id, portal=camera.helmet_portal,
                                    model_version=worker.model_version)
            db_session.add(session)
            db_session.commit()
            db_session.refresh(session)
            worker.set_db_session_id(session.id)
            self._worker = worker

    def stop_camera(self) -> None:
        with self._lock:
            worker, self._worker = self._worker, None
        if worker is not None:
            worker.stop()

    def get_status(self) -> dict:
        worker = self._get_worker()
        return worker.get_status() if worker is not None else {"status": "no_camera"}

    def get_frame(self) -> bytes | None:
        worker = self._get_worker()
        return worker.get_frame() if worker is not None else None

    def _get_worker(self) -> HelmetWorker | None:
        with self._lock:
            return self._worker
