# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Helmet violation evidence storage (FR-29).

Same rules as snapshot_service.py (FR-16): outside the repository and the
web root, filenames carry only internal IDs, and a storage failure is caught
and logged -- it never blocks the violation record.

Three images per violation, because a reviewer needs different things from
each: the head crop to judge the helmet, the subject crop to see the whole
motorcycle (driver vs. passenger), the full frame for where it happened.
Subdirectory per day so FR-17 retention can drop old days cheaply.
"""
import datetime
import logging
import os
import time
from pathlib import Path

import cv2

logger = logging.getLogger(__name__)

HELMET_EVIDENCE_DIR = Path(os.environ.get(
    "HELMET_EVIDENCE_DIR",
    str(Path.home() / ".smart-cctv-monitor" / "helmet_evidence"),
))
JPEG_QUALITY = 92
HEAD_PAD_PX = 25
SUBJECT_PAD_PX = 60

def _crop(frame, box, pad: int, extra_top: int = 0):
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = (int(v) for v in box)
    return frame[max(0, y1 - pad - extra_top):min(h, y2 + pad), max(0, x1 - pad):min(w, x2 + pad)]

def save_helmet_evidence(session_id: int, track_key: tuple[int, int], frame, head_box, moto_box) -> dict[str, str | None]:
    """Returns {"head": path, "subject": path, "context": path}; any value may
    be None if that image failed to save."""
    paths: dict[str, str | None] = {"head": None, "subject": None, "context": None}
    try:
        day_dir = HELMET_EVIDENCE_DIR / datetime.date.today().isoformat()
        day_dir.mkdir(parents=True, exist_ok=True)
        stem = f"session{session_id}_moto{track_key[0]}_rider{track_key[1]}_{int(time.time() * 1000)}"
        # The subject crop reaches above the motorcycle box by three head
        # heights -- the motorcycle box stops at the handlebars, the rider's
        # head is above it.
        head_h = int(head_box[3] - head_box[1])
        images = {
            "head": _crop(frame, head_box, HEAD_PAD_PX),
            "subject": _crop(frame, moto_box, SUBJECT_PAD_PX, extra_top=head_h * 3),
            "context": frame,
        }
        for name, image in images.items():
            if image.size == 0:
                continue
            path = day_dir / f"{stem}_{name}.jpg"
            if cv2.imwrite(str(path), image, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]):
                paths[name] = str(path)
    except Exception:
        logger.exception("Failed to save helmet evidence")
    return paths

def delete_expired_helmet_evidence(retention_days: int, now: datetime.datetime | None = None) -> int:
    """FR-17 via FR-29: same retention period as overspeed snapshots. Leaves
    the violation rows (and their now-dangling paths) in place as history."""
    if not HELMET_EVIDENCE_DIR.is_dir():
        return 0
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cutoff = now - datetime.timedelta(days=retention_days)
    deleted = 0
    for path in HELMET_EVIDENCE_DIR.rglob("*.jpg"):
        mtime = datetime.datetime.fromtimestamp(path.stat().st_mtime, tz=datetime.timezone.utc)
        if mtime < cutoff:
            path.unlink()
            deleted += 1
    for day_dir in HELMET_EVIDENCE_DIR.iterdir():
        if day_dir.is_dir() and not any(day_dir.iterdir()):
            day_dir.rmdir()
    return deleted
