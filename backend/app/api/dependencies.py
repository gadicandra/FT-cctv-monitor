"""Shared FastAPI dependencies for backend/app/api/ routers."""
from fastapi import Request

from backend.app.services.worker_manager import WorkerManager


def get_worker_manager(request: Request) -> WorkerManager:
    return request.app.state.worker_manager
