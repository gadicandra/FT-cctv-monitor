# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Camera CRUD and control endpoints (FR-01, FR-03, FR-04, FR-22).

Thin routers only: this module talks to the DB and to WorkerManager and
nothing else. It must never import from vision/ -- that boundary is FR-23,
enforced by tests/test_boundaries.py.
"""
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_current_user, require_developer, get_worker_manager
from backend.app.db.database import get_db
from backend.app.db.models import Camera
from backend.app.schemas.camera import CameraCreate, CameraResponse, CameraUpdate
from backend.app.schemas.connection_test import ConnectionTestRequest, ConnectionTestResponse
from backend.app.services.connection_test_service import test_camera_connection
from backend.app.services.worker import CalibrationError
from backend.app.services.worker_manager import CameraAlreadyRunningError, WorkerManager

REPO_ROOT = Path(__file__).resolve().parents[3]

# FR-01: "For source_type: file, path must resolve inside a configured
# allowlisted directory -- an arbitrary filesystem path is a path-traversal
# vulnerability." datasets/videos/ is the one allowlisted directory per
# the project conventions.
ALLOWED_FILE_SOURCE_DIR = (REPO_ROOT / "datasets" / "videos").resolve()

# Pilot-scope auth (M1.6 addendum): every camera endpoint requires a
# logged-in session -- this is a surveillance/monitoring admin panel, not
# a public dashboard. This is FR-25 applied broadly, not FR-26
# (role-based authorization, still M2) -- there is only one role here,
# "logged in," not distinct operator/supervisor permissions per endpoint.
router = APIRouter(prefix="/api/cameras", tags=["cameras"], dependencies=[Depends(require_developer)])


def _source_host(source_type: str, source_url: str | None) -> str | None:
    """Strip credentials from source_url before it ever reaches a response.

    An rtsp:// URL may embed a username/password; only the host (plus port,
    if present) is safe to display. A file path carries no credentials.
    """
    if not source_url:
        return None
    if source_type == "rtsp":
        parsed = urlparse(source_url)
        if not parsed.hostname:
            return None
        return f"{parsed.hostname}:{parsed.port}" if parsed.port else parsed.hostname
    return source_url


def _to_response(camera: Camera) -> CameraResponse:
    return CameraResponse(
        id=camera.id,
        name=camera.name,
        location=camera.location,
        source_type=camera.source_type,
        source_host=_source_host(camera.source_type, camera.source_url),
        speed_limit_kmh=camera.speed_limit_kmh,
        direction_a_label=camera.direction_a_label,
        direction_b_label=camera.direction_b_label,
        helmet_portal=camera.helmet_portal,
        status=camera.status,
        is_deleted=camera.is_deleted,
        created_at=camera.created_at,
        updated_at=camera.updated_at,
    )


def _validate_file_source(source_url: str | None) -> None:
    if not source_url:
        raise HTTPException(status_code=422, detail="source_url is required for source_type 'file'")
    resolved = (REPO_ROOT / source_url).resolve()
    if not resolved.is_relative_to(ALLOWED_FILE_SOURCE_DIR):
        raise HTTPException(
            status_code=422,
            detail=f"source_url must resolve inside {ALLOWED_FILE_SOURCE_DIR.relative_to(REPO_ROOT)}",
        )


@router.post("", response_model=CameraResponse)
def create_camera(camera_in: CameraCreate, db: Session = Depends(get_db)) -> CameraResponse:
    if camera_in.source_type == "file":
        _validate_file_source(camera_in.source_url)

    existing = db.query(Camera).filter(Camera.name == camera_in.name, Camera.is_deleted == False).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"A camera named '{camera_in.name}' already exists")

    camera = Camera(**camera_in.model_dump())
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return _to_response(camera)


@router.get("")
def list_cameras(db: Session = Depends(get_db)) -> list[CameraResponse]:
    cameras = db.query(Camera).filter(Camera.is_deleted == False).order_by(Camera.id).all()
    return [_to_response(c) for c in cameras]


class StartCameraRequest(BaseModel):
    camera_id: int


# NOTE: these literal-path routes (/start, /stop, /status, /test-connection)
# must stay registered before the parameterized /{camera_id} routes below --
# FastAPI/Starlette matches routes in registration order, and "/status"
# would otherwise be swallowed by GET /{camera_id} (camera_id="status"
# fails int parsing -> a wrong 422 instead of running get_status()).
@router.post("/test-connection", response_model=ConnectionTestResponse)
def test_connection(body: ConnectionTestRequest) -> ConnectionTestResponse:
    """FR-02: tried before a camera is saved -- takes the same fields a
    CameraCreate would, but never touches the database."""
    result = test_camera_connection(body.source_type, body.source_url, body.credential_ref)
    return ConnectionTestResponse(**{k: v for k, v in result.items() if k in ConnectionTestResponse.model_fields})


@router.post("/start")
def start_camera(
    request: Request,
    body: StartCameraRequest,
    manager: WorkerManager = Depends(get_worker_manager),
    db: Session = Depends(get_db),
) -> dict:
    watchdog = request.app.state.watchdog
    if body.camera_id == watchdog.camera_id:
        watchdog.resume()
    try:
        manager.start_camera(body.camera_id, db)
    except CameraAlreadyRunningError:
        raise HTTPException(status_code=409, detail="Camera already running")
    except CalibrationError as e:
        raise HTTPException(status_code=409, detail={"reason": "calibration_required", "message": str(e)})

    return {"status": "started", "camera_id": body.camera_id}


@router.post("/stop")
def stop_camera(request: Request, manager: WorkerManager = Depends(get_worker_manager)) -> dict:
    # A deliberate stop: the 24/7 watchdog must not restart it until Start.
    request.app.state.watchdog.pause()
    manager.stop_camera()
    return {"status": "stopped"}


@router.get("/status")
def get_status(manager: WorkerManager = Depends(get_worker_manager)) -> dict:
    return manager.get_status()


def _get_active_camera_or_404(camera_id: int, db: Session) -> Camera:
    camera = db.query(Camera).filter(Camera.id == camera_id, Camera.is_deleted == False).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    return camera


@router.get("/{camera_id}")
def get_camera(camera_id: int, db: Session = Depends(get_db)) -> CameraResponse:
    return _to_response(_get_active_camera_or_404(camera_id, db))


@router.put("/{camera_id}")
def update_camera(camera_id: int, camera_in: CameraUpdate, db: Session = Depends(get_db)) -> CameraResponse:
    camera = _get_active_camera_or_404(camera_id, db)
    updates = camera_in.model_dump(exclude_unset=True)

    new_name = updates.get("name")
    if new_name and new_name != camera.name:
        existing = db.query(Camera).filter(
            Camera.name == new_name, Camera.is_deleted == False, Camera.id != camera_id
        ).first()
        if existing:
            raise HTTPException(status_code=409, detail=f"A camera named '{new_name}' already exists")

    new_source_type = updates.get("source_type", camera.source_type)
    new_source_url = updates.get("source_url", camera.source_url)
    if new_source_type == "file" and "source_url" in updates:
        _validate_file_source(new_source_url)

    # FR-07: editing the source URL invalidates the active calibration --
    # a calibration is only valid for the frame it was created from.
    source_url_changed = "source_url" in updates and new_source_url != camera.source_url
    if source_url_changed:
        from backend.app.db.models import Calibration

        active_calibration = db.query(Calibration).filter(
            Calibration.camera_id == camera.id, Calibration.is_active == True
        ).first()
        if active_calibration:
            active_calibration.is_active = False
        camera.status = "unconfigured"

    for field, value in updates.items():
        setattr(camera, field, value)

    db.commit()
    db.refresh(camera)
    return _to_response(camera)


@router.delete("/{camera_id}")
def delete_camera(camera_id: int, db: Session = Depends(get_db)) -> dict:
    camera = _get_active_camera_or_404(camera_id, db)
    # FR-03: soft-delete only -- speed records keep their foreign key so
    # history stays readable.
    camera.is_deleted = True
    db.commit()
    return {"status": "deleted", "id": camera_id}
