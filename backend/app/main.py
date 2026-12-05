# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FastAPI app factory (FR-22/FR-23).

Owns the one WorkerManager instance for this process and hands it to
routers via app.state + a dependency (backend/app/api/cameras.py) --
routers never construct their own WorkerManager or reach past it into
vision/.
"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api import auth, cameras, records, settings, streams, calibrations, helmet, diska, diska_upload
from backend.app.db.database import SessionLocal
from backend.app.services.diska_batch import DiskaBatchRunner
from backend.app.services.watchdog import Watchdog
from backend.app.services.helmet_worker_manager import HelmetWorkerManager
from backend.app.services.worker_manager import WorkerManager

# PRD Section 15.2: CORS must be scoped down before any real deployment --
# the frontend is served from this same FastAPI app (StaticFiles mount
# below), so same-origin requests work with an empty allowlist; this only
# matters for a separately-hosted frontend or dev tooling hitting the API
# from another origin. Comma-separated, e.g.
# "https://dtntf-pilot.example.edu". Empty (the default) allows no
# cross-origin access at all.
CORS_ALLOWED_ORIGINS = [
    origin.strip() for origin in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if origin.strip()
]

# "full": every analytic. "speed": speed enforcement only (live speed camera,
# DISKA batch and upload) for a server too small for the 1280-px helmet
# model -- the helmet API is not mounted and the dashboard hides its menu.
EDITION = os.environ.get("NETRA_EDITION", "full")
if EDITION not in ("full", "speed"):
    raise RuntimeError(f"NETRA_EDITION must be 'full' or 'speed', not {EDITION!r}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.worker_manager = WorkerManager()
    # PRD §6.9: the helmet analytic has its own slot, independent of the
    # speed camera's -- both can run at once.
    if EDITION == "full":
        app.state.helmet_worker_manager = HelmetWorkerManager()
    # PRD §6.10: batch runs share the speed worker's slot.
    app.state.diska_runner = DiskaBatchRunner(app.state.worker_manager)
    # 24/7 speed camera (ALWAYS_ON_CAMERA_ID): restarted on failure, alert
    # after ALWAYS_ON_MAX_RETRIES consecutive failures.
    app.state.watchdog = Watchdog(app.state.worker_manager, app.state.diska_runner, SessionLocal)
    app.state.watchdog.start()
    yield
    app.state.watchdog.stop()
    app.state.diska_runner.stop()
    if EDITION == "full":
        app.state.helmet_worker_manager.stop_camera()


def create_app() -> FastAPI:
    app = FastAPI(title="NETRA", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


    # streams.router's literal GET /stream must be registered before
    # cameras.router's GET /{camera_id} -- Starlette matches routes across
    # the whole app in registration order, and an int-typed path param
    # matches "stream" as a candidate (then fails int parsing -> a wrong
    # 422) before Starlette ever tries a route registered later. Same
    # reasoning as cameras.py's own /start-/stop-/status-before-{camera_id}
    # ordering, just across routers instead of within one.
    app.include_router(streams.router)
    app.include_router(cameras.router)
    app.include_router(records.router)
    app.include_router(calibrations.router)
    app.include_router(auth.router)
    app.include_router(settings.router)
    if EDITION == "full":
        app.include_router(helmet.router)
    app.include_router(diska.router)
    app.include_router(diska_upload.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "edition": EDITION}

    # Mount frontend UI
    from fastapi.staticfiles import StaticFiles

    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    frontend_dir = os.path.join(base_dir, "frontend")
    os.makedirs(frontend_dir, exist_ok=True)

    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

    return app


app = create_app()
