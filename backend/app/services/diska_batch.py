# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""DISKA batch runner (PRD §6.10, FR-31-FR-35).

    list DISKA input folder -> for each new video:
        stream it (FR-31) -> speed worker, frames scaled to the calibration
        (FR-32), records stamped with recording time (FR-33)
        -> overspeed .xlsx + snapshot .zip -> upload to DISKA (FR-35)

Runs on the speed WorkerManager's single slot -- a live speed camera and a
batch run never process at the same time (FR-34). One video at a time, in
name order, in one background thread.
"""
import datetime
import io
import logging
import threading
import time
import zipfile
from pathlib import Path

from backend.app.db.database import SessionLocal
from backend.app.db.models import Calibration, Camera, DiskaFile, ProcessingSession, SpeedRecord
from backend.app.services.diska_client import DiskaClient, DiskaConfig, DiskaError
from backend.app.services.recording_name import LOCAL_TZ, RecordingNameError, recording_start_utc
from backend.app.services.xlsx_export import build_xlsx

logger = logging.getLogger(__name__)

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
POLL_SECONDS = 2.0
# FR-35: result folders on DISKA older than this are deleted by the retention
# job. Agreed with the SHE team; not the local snapshot period (FR-17).
DEFAULT_RESULT_RETENTION_DAYS = 60

class BatchAlreadyRunningError(Exception):
    pass

def _local(dt: datetime.datetime | None) -> datetime.datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=datetime.timezone.utc).astimezone(LOCAL_TZ)

def build_results(records: list, camera_name: str, video_name: str) -> tuple[bytes, bytes | None]:
    """(xlsx, zip-or-None) for one video's overspeed records. An empty sheet
    still gets a row saying nothing was found (FR-35), so "processed, no
    violations" is distinguishable from "not processed"."""
    rows = []
    for rec in records:
        exit_local = _local(rec.exit_timestamp)
        rows.append([
            rec.id, camera_name, video_name,
            exit_local.strftime("%Y-%m-%d") if exit_local else "",
            exit_local.strftime("%H:%M:%S") if exit_local else "",
            rec.vehicle_class.capitalize(), round(rec.speed_kmh, 2), rec.applied_speed_limit_kmh,
            rec.direction or "", rec.quality_flag or "",
            Path(rec.snapshot_path).name if rec.snapshot_path else "",
        ])
    if not rows:
        rows.append(["", camera_name, video_name, "", "", "Tidak ada pelanggar", "", "", "", "", ""])
    xlsx = build_xlsx(
        "Pelanggar",
        ["ID", "KAMERA", "VIDEO", "TANGGAL", "JAM (WIB)", "KELAS", "KECEPATAN (km/jam)", "BATAS", "ARAH", "KUALITAS", "FOTO"],
        rows,
        [8, 18, 34, 12, 11, 12, 18, 8, 10, 12, 40],
    )

    photos = [r for r in records if r.snapshot_path and Path(r.snapshot_path).exists()]
    if not photos:
        return xlsx, None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:  # JPEGs don't compress
        for rec in photos:
            zf.write(rec.snapshot_path, arcname=Path(rec.snapshot_path).name)
    return xlsx, buf.getvalue()

class DiskaBatchRunner:
    """One batch run at a time. Thread-safe status for the API."""

    def __init__(self, worker_manager, client_factory=None) -> None:
        self._manager = worker_manager
        self._client_factory = client_factory or (lambda: DiskaClient(DiskaConfig.from_env()))
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._state = {"status": "idle", "current": None, "done": 0, "total": 0, "error": None}

    def status(self) -> dict:
        with self._lock:
            state = dict(self._state)
        if state["status"] == "running":
            worker = self._manager.get_status()
            state["frames_processed"] = worker.get("frames_processed")
            state["frame_count"] = worker.get("frame_count")
            state["fps"] = worker.get("fps")
        return state

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, camera_id: int) -> None:
        with self._lock:
            if self.is_running():
                raise BatchAlreadyRunningError("A DISKA batch run is already in progress")
            if self._manager.get_status().get("status") == "running":
                raise BatchAlreadyRunningError("A speed camera is running; stop it first")
            client = self._client_factory()  # raises DiskaError if env is missing
            self._stop.clear()
            self._state = {"status": "running", "current": None, "done": 0, "total": 0, "error": None}
            self._thread = threading.Thread(target=self._run, args=(client, camera_id), daemon=True, name="diska-batch")
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._manager.stop_camera()
        if self._thread is not None:
            self._thread.join(timeout=10)

    # --- background thread -------------------------------------------------

    def _run(self, client: DiskaClient, camera_id: int) -> None:
        try:
            pending = self._queue(client, camera_id)
            with self._lock:
                self._state["total"] = len(pending)
            for file_id in pending:
                if self._stop.is_set():
                    break
                self._process_one(client, camera_id, file_id)
                with self._lock:
                    self._state["done"] += 1
            with self._lock:
                self._state["status"] = "stopped" if self._stop.is_set() else "finished"
                self._state["current"] = None
        except Exception as exc:  # noqa: BLE001 -- report, never die silently
            logger.exception("DISKA batch run failed")
            with self._lock:
                self._state["status"] = "error"
                self._state["error"] = str(exc)

    def _queue(self, client: DiskaClient, camera_id: int) -> list[int]:
        """FR-34: new (path, etag) pairs become queued rows; earlier errors
        are retried. Returns ids to process, in name order."""
        videos = client.list_videos(client.config.input_dir)
        db = SessionLocal()
        try:
            ids = []
            for video in videos:
                row = db.query(DiskaFile).filter(
                    DiskaFile.camera_id == camera_id, DiskaFile.path == video.path, DiskaFile.etag == video.etag
                ).first()
                if row is None:
                    row = DiskaFile(camera_id=camera_id, path=video.path, etag=video.etag,
                                    size_bytes=video.size, status="queued")
                    db.add(row)
                    db.commit()
                if row.status in ("queued", "error", "processing"):
                    ids.append(row.id)
            return ids
        finally:
            db.close()

    def _set_file(self, file_id: int, **fields) -> None:
        db = SessionLocal()
        try:
            db.query(DiskaFile).filter(DiskaFile.id == file_id).update(fields)
            db.commit()
        finally:
            db.close()

    def _process_one(self, client: DiskaClient, camera_id: int, file_id: int) -> None:
        db = SessionLocal()
        try:
            row = db.query(DiskaFile).filter(DiskaFile.id == file_id).one()
            path = row.path
        finally:
            db.close()
        name = path.rsplit("/", 1)[-1]
        with self._lock:
            self._state["current"] = name
        logger.info("DISKA batch: processing %s", name)

        try:
            start_utc = recording_start_utc(name)
        except RecordingNameError as e:
            self._set_file(file_id, status="error", error_message=str(e), processed_at=datetime.datetime.utcnow())
            return
        self._set_file(file_id, status="processing", error_message=None, recording_start=start_utc)

        try:
            self._manager.start_recorded(camera_id, client.stream_url(path), start_utc, SessionLocal(), recording_name=name)
        except Exception as e:  # CalibrationError, HTTPException, ...
            self._set_file(file_id, status="error", error_message=str(getattr(e, "detail", e)),
                           processed_at=datetime.datetime.utcnow())
            return

        status = self._wait_for_worker()
        if status.get("status") == "error" or not status.get("completed"):
            message = status.get("error_message") or "stopped before the end of the video"
            self._set_file(file_id, status="error", error_message=message, processed_at=datetime.datetime.utcnow())
            self._manager.stop_camera()
            return
        session_id = self._manager.current_session_id()
        start_utc = self._manager.get_recording_start() or start_utc
        self._manager.stop_camera()
        self._set_file(file_id, recording_start=start_utc)

        try:
            overspeed, result_dir = self._upload_results(client, camera_id, session_id, name, start_utc)
        except DiskaError as e:
            # FR-35: an upload failure is retried next run, not marked done.
            self._set_file(file_id, status="error", session_id=session_id, error_message=f"upload: {e}",
                           processed_at=datetime.datetime.utcnow())
            return
        self._set_file(file_id, status="done", session_id=session_id, overspeed_count=overspeed,
                       result_dir=result_dir, processed_at=datetime.datetime.utcnow())

    def _wait_for_worker(self) -> dict:
        while True:
            status = self._manager.get_status()
            if status.get("status") != "running":
                return status
            if self._stop.is_set():
                self._manager.stop_camera()
                return {"status": "stopped", "completed": False, "error_message": "batch stopped"}
            time.sleep(POLL_SECONDS)

    def _upload_results(self, client: DiskaClient, camera_id: int, session_id: int, name: str,
                        start_utc: datetime.datetime) -> tuple[int, str]:
        db = SessionLocal()
        try:
            camera = db.query(Camera).filter(Camera.id == camera_id).one()
            records = db.query(SpeedRecord).filter(
                SpeedRecord.session_id == session_id, SpeedRecord.is_overspeed == True  # noqa: E712
            ).order_by(SpeedRecord.exit_timestamp).all()
            xlsx, photos = build_results(records, camera.name, name)
        finally:
            db.close()

        stem = name.rsplit(".", 1)[0]
        result_dir = f"{client.config.output_dir.strip('/')}/{_local(start_utc):%Y-%m-%d}"
        client.upload(f"{result_dir}/{stem}_pelanggar.xlsx", xlsx, XLSX_MEDIA_TYPE)
        if photos is not None:
            client.upload(f"{result_dir}/{stem}_foto.zip", photos, "application/zip")
        return len(records), result_dir

def delete_expired_results(client: DiskaClient, retention_days: int = DEFAULT_RESULT_RETENTION_DAYS,
                           today: datetime.date | None = None) -> int:
    """FR-35: delete dated result folders (YYYY-MM-DD) older than retention.
    Anything not named like a date is left alone -- the folder is shared,
    and other people may keep their own files in it."""
    today = today or datetime.datetime.now(LOCAL_TZ).date()
    _, folders = client.list_dir(client.config.output_dir)
    deleted = 0
    for folder in folders:
        try:
            day = datetime.date.fromisoformat(folder.rsplit("/", 1)[-1])
        except ValueError:
            continue
        if (today - day).days > retention_days:
            client.delete(folder + "/")
            deleted += 1
    return deleted
