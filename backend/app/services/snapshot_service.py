# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Overspeed snapshot storage (FR-16) and retention (FR-17).

Snapshots live outside the repository and outside the web root (FR-16) --
SNAPSHOT_STORAGE_DIR is configurable via an environment variable so a real
deployment can point it anywhere, and defaults to a directory under the
user's home, nowhere near this repo or frontend/.
"""
import datetime
import logging
import os
import time
from pathlib import Path

import cv2

logger = logging.getLogger(__name__)

SNAPSHOT_STORAGE_DIR = Path(os.environ.get(
    "SNAPSHOT_STORAGE_DIR",
    str(Path.home() / ".smart-cctv-monitor" / "snapshots"),
))

# FR-17 defaults. Overridable per-deployment via the settings row
# (backend/app/db/models.py:RetentionSettings) surfaced in the admin UI --
# these are only the fallback before that row exists.
DEFAULT_SNAPSHOT_RETENTION_DAYS = 30
DEFAULT_SPEED_RECORD_RETENTION_DAYS = 365


def save_snapshot(session_id: int, track_id: int, annotated_frame) -> str | None:
    """Save an annotated frame as a JPEG. Returns the absolute path, or
    None if storage failed -- a failure here must never block the speed
    record itself from being written (FR-16).

    Filename carries no personally identifying information -- just the
    processing session, track ID, and a millisecond timestamp, all of
    which are internal identifiers, never a plate number or a name.
    """
    try:
        SNAPSHOT_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"session{session_id}_track{track_id}_{int(time.time() * 1000)}.jpg"
        output_path = SNAPSHOT_STORAGE_DIR / filename
        cv2.imwrite(str(output_path), annotated_frame)
        return str(output_path)
    except Exception:
        logger.exception("Failed to save overspeed snapshot")
        return None


def delete_expired_snapshots(retention_days: int, now: datetime.datetime | None = None) -> int:
    """FR-17: delete snapshot files older than the retention period.

    Only touches files under SNAPSHOT_STORAGE_DIR -- never the
    speed_records rows themselves (FR-17 gives snapshots and speed records
    separate retention periods; the record's snapshot_path is left in
    place on the row as history that a snapshot once existed and expired,
    not cleared).
    """
    if not SNAPSHOT_STORAGE_DIR.is_dir():
        return 0

    now = now or datetime.datetime.now(datetime.timezone.utc)
    cutoff = now - datetime.timedelta(days=retention_days)

    deleted = 0
    for path in SNAPSHOT_STORAGE_DIR.glob("*.jpg"):
        mtime = datetime.datetime.fromtimestamp(path.stat().st_mtime, tz=datetime.timezone.utc)
        if mtime < cutoff:
            path.unlink()
            deleted += 1
    return deleted
