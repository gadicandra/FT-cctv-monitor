"""FastAPI app factory (FR-22/FR-23).

Owns the one WorkerManager instance for this process and hands it to
routers via app.state + a dependency (backend/app/api/cameras.py) --
routers never construct their own WorkerManager or reach past it into
vision/.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api import cameras, records, streams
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

    app.include_router(cameras.router)
    app.include_router(streams.router)
    app.include_router(records.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
