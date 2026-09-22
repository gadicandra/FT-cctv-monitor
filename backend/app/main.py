"""FastAPI app factory (FR-22/FR-23).

Owns the one WorkerManager instance for this process and hands it to
routers via app.state + a dependency (backend/app/api/cameras.py) --
routers never construct their own WorkerManager or reach past it into
vision/.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api import auth, cameras, records, settings, streams, calibrations
from backend.app.services.worker_manager import WorkerManager


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.worker_manager = WorkerManager()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Smart CCTV Speed Monitor", version="0.1.0", lifespan=lifespan)

    # M1 development only: every origin allowed, no credentials. Must be
    # scoped down before any real deployment -- see PRD Section 15.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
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

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}
        
    # Mount frontend UI
    import os
    from fastapi.staticfiles import StaticFiles
    
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    frontend_dir = os.path.join(base_dir, "frontend")
    os.makedirs(frontend_dir, exist_ok=True)
    
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

    return app


app = create_app()
