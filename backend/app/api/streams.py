# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""MJPEG live-stream endpoint (FR-18).

Thin router only: reads frames through WorkerManager, nothing else. Must
never import from vision/ -- that boundary is FR-23, enforced by
tests/test_boundaries.py.
"""
import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from backend.app.api.dependencies import get_current_user, require_developer, get_worker_manager
from backend.app.services.worker_manager import WorkerManager

logger = logging.getLogger(__name__)

# Pilot-scope auth (M1.6 addendum): the live feed is not public -- see
# cameras.py's router for the same reasoning.
router = APIRouter(prefix="/api/cameras", tags=["cameras"], dependencies=[Depends(require_developer)])

MJPEG_BOUNDARY = "frame"
# 40ms poll interval (25Hz ceiling): within the 30-50ms band asked for, and
# fast enough that a disconnect or a camera stop is noticed well inside the
# 10s cleanup window.
FRAME_POLL_INTERVAL_SECONDS = 0.04


async def _mjpeg_frames(manager: WorkerManager, request: Request):
    """Yield multipart MJPEG parts for as long as the camera stays running
    and the client stays connected. Latest-frame-wins: each iteration reads
    whatever WorkerManager currently has -- an older frame this generator
    hasn't had a chance to send yet is simply never sent, not queued.

    Ends the stream (returns, closing the response body) instead of
    raising, on either condition -- a disconnected client or a stopped
    camera are both a normal, expected end of this stream, not an error.
    """
    try:
        while True:
            if await request.is_disconnected():
                return
            if manager.get_status()["status"] != "running":
                return

            frame = manager.get_frame()
            if frame is not None:
                yield (
                    b"--" + MJPEG_BOUNDARY.encode() + b"\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"\r\n" + frame + b"\r\n"
                )

            await asyncio.sleep(FRAME_POLL_INTERVAL_SECONDS)
    finally:
        logger.info("MJPEG stream closed")


@router.get("/stream")
async def stream_camera(request: Request, manager: WorkerManager = Depends(get_worker_manager)):
    if manager.get_status()["status"] != "running":
        raise HTTPException(status_code=404, detail="No camera running")

    return StreamingResponse(
        _mjpeg_frames(manager, request),
        media_type=f"multipart/x-mixed-replace; boundary={MJPEG_BOUNDARY}",
    )
