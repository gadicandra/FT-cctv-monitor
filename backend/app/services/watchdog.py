# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Keeps the 24/7 speed camera running.

ALWAYS_ON_CAMERA_ID (in .env) names the speed camera that must run around
the clock. Whenever it is not running -- server restart, camera crash, an
RTSP open that failed -- it is started again, waiting 30 s, 1, 2, 4 ... min
between attempts. After MAX_RETRIES consecutive failures an alert is raised
(red banner on every dashboard page) and it keeps trying every
SLOW_RETRY_SECONDS until the camera comes back, which clears the alert.

A camera a developer stopped on purpose, or a DISKA batch using the speed
slot, is left alone: the watchdog only acts when the slot is free.
"""
import datetime
import logging
import os
import threading

logger = logging.getLogger(__name__)

MAX_RETRIES = int(os.environ.get("ALWAYS_ON_MAX_RETRIES", "10"))
FIRST_RETRY_SECONDS = 30
SLOW_RETRY_SECONDS = 600
CHECK_SECONDS = 15
# A run shorter than this that ends in error counts as a failed start.
HEALTHY_AFTER_SECONDS = 120

class Watchdog:
    def __init__(self, worker_manager, diska_runner, session_factory) -> None:
        raw = os.environ.get("ALWAYS_ON_CAMERA_ID", "").strip()
        self.camera_id = int(raw) if raw.isdigit() else None
        self._manager = worker_manager
        self._diska = diska_runner
        self._sessions = session_factory
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._paused = False  # a developer pressed Stop
        self._failures = 0
        self._next_try = datetime.datetime.min
        self._running_since: datetime.datetime | None = None
        self._last_error: str | None = None
        self._alert_since: datetime.datetime | None = None
        self._attempt_open = False  # a start was made and not yet judged
        self._started_at: datetime.datetime | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self.camera_id is None:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True, name="always-on-watchdog")
        self._thread.start()
        logger.info("Watchdog: keeping camera %d running 24/7", self.camera_id)

    def stop(self) -> None:
        self._stop.set()

    def pause(self) -> None:
        """A deliberate Stop from the dashboard: do not restart it."""
        with self._lock:
            self._paused = True

    def resume(self) -> None:
        """Start pressed: watch again and try now. The failure count and any
        alert stay until the camera actually runs healthily."""
        with self._lock:
            self._paused = False
            self._next_try = datetime.datetime.min

    def status(self) -> dict:
        with self._lock:
            return {
                "enabled": self.camera_id is not None,
                "camera_id": self.camera_id,
                "paused": self._paused,
                "failures": self._failures,
                "max_retries": MAX_RETRIES,
                "alert": self._alert_since is not None,
                "alert_since": self._alert_since.isoformat() + "Z" if self._alert_since else None,
                "last_error": self._last_error,
                "next_try": self._next_try.isoformat() + "Z" if self._failures else None,
            }

    def _loop(self) -> None:
        while not self._stop.wait(CHECK_SECONDS):
            try:
                self.tick(datetime.datetime.utcnow())
            except Exception:  # noqa: BLE001 -- the watchdog itself must never die
                logger.exception("Watchdog tick failed")

    def tick(self, now: datetime.datetime) -> None:
        """One check. Separate from the loop so it can be tested.

        Every start the watchdog makes is one attempt. An attempt fails if
        the stream cannot be opened, or if the camera stops before running
        HEALTHY_AFTER_SECONDS. A camera that drops mid-run (worker
        reconnecting) is taken over: stopped and restarted here, so every
        retry is counted the same way and the limit means something."""
        status = self._manager.get_status()
        state, mine = status.get("status"), status.get("camera_id") == self.camera_id
        with self._lock:
            if self._paused or self._diska.is_running():
                return
            if state == "running" and not mine:
                return  # a developer is running another speed camera on purpose
            if state == "running":
                self._attempt_open = False
                if self._running_since is None:
                    self._running_since = self._started_at or now
                if (now - self._running_since).total_seconds() >= HEALTHY_AFTER_SECONDS and self._failures:
                    if self._alert_since is not None:
                        logger.warning("Watchdog: camera %d recovered", self.camera_id)
                    self._failures, self._alert_since, self._last_error = 0, None, None
                return

            # Not running: count the attempt or the drop that ended here, once.
            was_up = self._running_since is not None
            if mine and status.get("error_message"):
                self._last_error = status.get("error_message")
            if self._attempt_open or was_up:
                self._record_failure(now)
            self._attempt_open, self._running_since, self._started_at = False, None, None
            due = now >= self._next_try

        if state == "error" and mine:
            self._manager.stop_camera()  # also ends a worker stuck reconnecting
        if not due:
            return
        logger.info("Watchdog: starting camera %d (failures so far: %d)", self.camera_id, self._failures)
        db = self._sessions()
        try:
            self._manager.start_camera(self.camera_id, db)
            with self._lock:
                self._attempt_open = True
                # Healthy time counts from the start, not from the next check.
                self._started_at = now
        except Exception as e:  # noqa: BLE001 -- calibration missing, camera deleted, ...
            with self._lock:
                self._last_error = str(getattr(e, "detail", e))
                self._record_failure(now)
        finally:
            db.close()

    def _record_failure(self, now: datetime.datetime) -> None:
        self._failures += 1
        if self._failures >= MAX_RETRIES:
            if self._alert_since is None:
                self._alert_since = now
                logger.error("Watchdog: camera %d failed %d times in a row: %s",
                             self.camera_id, self._failures, self._last_error)
            delay = SLOW_RETRY_SECONDS
        else:
            delay = min(FIRST_RETRY_SECONDS * 2 ** (self._failures - 1), SLOW_RETRY_SECONDS)
        self._next_try = now + datetime.timedelta(seconds=delay)
