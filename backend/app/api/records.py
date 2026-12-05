# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Speed-records data endpoint (FR-20: table and filtering).

Thin router only: reads through WorkerManager, nothing else. Must never
import from vision/ -- that boundary is FR-23, enforced by
tests/test_boundaries.py.
"""
import datetime
import io
import logging
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response

from backend.app.api.dependencies import get_current_user, get_worker_manager, require_developer
from backend.app.db.models import User
from backend.app.services.worker_manager import WorkerManager
from backend.app.services.xlsx_export import build_xlsx

# Pilot-scope auth (M1.6 addendum): see cameras.py's router for the
# reasoning -- speed records are not public.
router = APIRouter(prefix="/api", tags=["records"], dependencies=[Depends(get_current_user)])

from sqlalchemy.orm import Session
from sqlalchemy.orm.query import Query
from backend.app.db.database import get_db

logger = logging.getLogger(__name__)

@router.get("/alerts")
def alerts(request: Request) -> dict:
    """24/7 camera health for the dashboard banner, every role."""
    return request.app.state.watchdog.status()

@router.get("/speed-cameras")
def list_speed_cameras(db: Session = Depends(get_db)) -> list[dict]:
    """Names for the Speed Records camera filter -- read-only, for every
    role. No source URL, credential or calibration is exposed."""
    from backend.app.db.models import Camera
    rows = db.query(Camera.id, Camera.name).filter(Camera.is_deleted == False, Camera.helmet_portal.is_(None)).order_by(Camera.id).all()  # noqa: E712
    return [{"id": r.id, "name": r.name} for r in rows]

MAX_PAGE_SIZE = 200

# Caps how many snapshots one ZIP download can bundle -- generous for a
# single-camera pilot's scale (a 40-minute session produced ~150
# overspeed records), but a filter matching the whole table's history
# shouldn't be allowed to build an unbounded ZIP in memory.
MAX_ZIP_SNAPSHOTS = 500

# Excel's hard limit is ~1M rows; this keeps one export from building a
# huge workbook in memory. Hit it -> narrow the filters.
MAX_EXPORT_ROWS = 100_000

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _filtered_speed_records_query(
    db: Session,
    camera_id: int | None,
    vehicle_class: str | None,
    overspeed_only: bool,
    start_time: str | None,
    end_time: str | None,
    speed_min: float | None,
    speed_max: float | None,
) -> Query:
    """Shared by the list endpoint and the ZIP download, so the two can
    never disagree about what a given set of filters matches."""
    from backend.app.db.models import SpeedRecord, Camera

    query = db.query(SpeedRecord, Camera.name.label("camera_name")).join(Camera, SpeedRecord.camera_id == Camera.id)

    if camera_id is not None:
        query = query.filter(SpeedRecord.camera_id == camera_id)
    if vehicle_class is not None:
        query = query.filter(SpeedRecord.vehicle_class == vehicle_class)
    if overspeed_only:
        query = query.filter(SpeedRecord.is_overspeed == True)
    if start_time is not None:
        query = query.filter(SpeedRecord.exit_timestamp >= _parse_time_param("start_time", start_time))
    if end_time is not None:
        query = query.filter(SpeedRecord.exit_timestamp <= _parse_time_param("end_time", end_time))
    if speed_min is not None:
        query = query.filter(SpeedRecord.speed_kmh >= speed_min)
    if speed_max is not None:
        query = query.filter(SpeedRecord.speed_kmh <= speed_max)

    return query


@router.get("/speed-records")
def list_speed_records(
    camera_id: int | None = None,
    vehicle_class: str | None = None,
    overspeed_only: bool = False,
    start_time: str | None = None,
    end_time: str | None = None,
    speed_min: float | None = None,
    speed_max: float | None = None,
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
    manager: WorkerManager = Depends(get_worker_manager)
) -> dict:
    from backend.app.db.models import SpeedRecord

    if page < 1:
        raise HTTPException(status_code=422, detail="page must be >= 1")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise HTTPException(status_code=422, detail=f"page_size must be between 1 and {MAX_PAGE_SIZE}")

    query = _filtered_speed_records_query(
        db, camera_id, vehicle_class, overspeed_only, start_time, end_time, speed_min, speed_max
    )

    total = query.count()
    records = (
        query.order_by(SpeedRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for rec, cam_name in records:
        items.append({
            "id": rec.id,
            "camera_id": rec.camera_id,
            "camera_name": cam_name,
            "track_id": rec.track_id,
            "vehicle_class": rec.vehicle_class,
            "speed_kmh": round(rec.speed_kmh, 2),
            "direction": rec.direction,
            "entry_timestamp": _utc_iso(rec.entry_timestamp),
            "exit_timestamp": _utc_iso(rec.exit_timestamp),
            "elapsed_seconds": round(rec.elapsed_seconds, 2) if rec.elapsed_seconds else None,
            "zone_distance_m": round(rec.zone_distance_m, 2) if rec.zone_distance_m else None,
            "is_overspeed": rec.is_overspeed,
            "applied_speed_limit_kmh": rec.applied_speed_limit_kmh,
            "quality_flag": rec.quality_flag,
            "has_snapshot": bool(rec.snapshot_path),
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "excluded_implausible": 0,
        "camera_status": manager.get_status()["status"],
    }


def _matching_snapshot_records(
    db: Session,
    camera_id: int | None,
    vehicle_class: str | None,
    overspeed_only: bool,
    start_time: str | None,
    end_time: str | None,
    speed_min: float | None,
    speed_max: float | None,
) -> list:
    query = _filtered_speed_records_query(
        db, camera_id, vehicle_class, overspeed_only, start_time, end_time, speed_min, speed_max
    )
    return [rec for rec, _ in query.all() if rec.snapshot_path and Path(rec.snapshot_path).exists()]


@router.get("/speed-records/snapshots-count")
def count_speed_record_snapshots(
    camera_id: int | None = None,
    vehicle_class: str | None = None,
    overspeed_only: bool = False,
    start_time: str | None = None,
    end_time: str | None = None,
    speed_min: float | None = None,
    speed_max: float | None = None,
    db: Session = Depends(get_db),
) -> dict:
    """Cheap pre-check before the ZIP download: how many snapshots would
    it actually bundle, without building the ZIP itself. The frontend
    uses this to show a clear message for a filter that matches zero
    snapshots, and to download the ZIP via a plain link (a real browser
    navigation, not fetch()+blob() -- the Content-Disposition: attachment
    on the ZIP response made at least one real browser's fetch() reject
    with a generic network error instead of delivering the response)."""
    records = _matching_snapshot_records(
        db, camera_id, vehicle_class, overspeed_only, start_time, end_time, speed_min, speed_max
    )
    return {"count": len(records)}


@router.get("/speed-records/snapshots.zip")
def download_speed_record_snapshots_zip(
    camera_id: int | None = None,
    vehicle_class: str | None = None,
    overspeed_only: bool = False,
    start_time: str | None = None,
    end_time: str | None = None,
    speed_min: float | None = None,
    speed_max: float | None = None,
    db: Session = Depends(get_db),
) -> Response:
    """Bundle every snapshot matching the given filters into one ZIP.

    Only overspeed records ever have a snapshot (FR-16) -- a filter that
    matches plenty of records but none of them overspeed will correctly
    produce an empty match here, not a bug.
    """
    records = _matching_snapshot_records(
        db, camera_id, vehicle_class, overspeed_only, start_time, end_time, speed_min, speed_max
    )

    if not records:
        raise HTTPException(status_code=404, detail="No snapshots match these filters")
    if len(records) > MAX_ZIP_SNAPSHOTS:
        raise HTTPException(
            status_code=422,
            detail=f"{len(records)} snapshots match these filters, more than the {MAX_ZIP_SNAPSHOTS} a single ZIP can bundle -- narrow the filters first",
        )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for rec in records:
            # One file per record, named so it's identifiable without
            # opening it -- not just the opaque original filename.
            timestamp = rec.exit_timestamp.strftime("%Y%m%dT%H%M%SZ") if rec.exit_timestamp else "unknown-time"
            arcname = f"record{rec.id}_{rec.vehicle_class}_{rec.speed_kmh:.0f}kmh_{timestamp}.jpg"
            zf.write(rec.snapshot_path, arcname=arcname)
    buffer.seek(0)

    filename = f"speed-record-snapshots-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/speed-records/export.xlsx")
def export_speed_records_xlsx(
    camera_id: int | None = None,
    vehicle_class: str | None = None,
    overspeed_only: bool = False,
    start_time: str | None = None,
    end_time: str | None = None,
    speed_min: float | None = None,
    speed_max: float | None = None,
    tz_offset_minutes: int = 0,
    db: Session = Depends(get_db),
) -> Response:
    """Spreadsheet of every speed record matching the filters: ID, camera,
    date, time, class, speed, status -- the same columns the table shows.

    Timestamps are stored in UTC; the browser sends its own offset
    (JS getTimezoneOffset(), minutes UTC minus local) so the sheet shows
    the same local date/time as the table instead of UTC.
    """
    from backend.app.db.models import SpeedRecord

    if not -14 * 60 <= tz_offset_minutes <= 14 * 60:
        raise HTTPException(status_code=422, detail="tz_offset_minutes must be within +-840")

    query = _filtered_speed_records_query(
        db, camera_id, vehicle_class, overspeed_only, start_time, end_time, speed_min, speed_max
    )
    total = query.count()
    if total == 0:
        raise HTTPException(status_code=404, detail="No speed records match these filters")
    if total > MAX_EXPORT_ROWS:
        raise HTTPException(
            status_code=422,
            detail=f"{total} records match these filters, more than the {MAX_EXPORT_ROWS} one export can hold -- narrow the filters first",
        )

    offset = datetime.timedelta(minutes=tz_offset_minutes)
    rows = []
    for rec, cam_name in query.order_by(SpeedRecord.id.desc()).all():
        local = rec.exit_timestamp - offset if rec.exit_timestamp else None
        rows.append([
            rec.id,
            cam_name,
            local.strftime("%Y-%m-%d") if local else "",
            local.strftime("%H:%M:%S") if local else "",
            rec.vehicle_class.capitalize(),
            round(rec.speed_kmh, 2),
            "Overspeed" if rec.is_overspeed else "OK",
        ])

    content = build_xlsx(
        "Speed Records",
        ["ID", "CAMERA", "DATE", "TIME", "CLASS", "SPEED", "STATUS"],
        rows,
        [8, 24, 12, 10, 12, 10, 12],
    )
    filename = f"speed-records-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.xlsx"
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# SQLite caps the number of bound variables per statement (999 on older
# builds), so deleting by id list is done in chunks.
DELETE_CHUNK_SIZE = 500


@router.delete("/speed-records", dependencies=[Depends(require_developer)])
def delete_speed_records(
    camera_id: int | None = None,
    vehicle_class: str | None = None,
    overspeed_only: bool = False,
    start_time: str | None = None,
    end_time: str | None = None,
    speed_min: float | None = None,
    speed_max: float | None = None,
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete the speed records matching the given filters, and
    their snapshot files. With no filters at all, that is every record.

    Irreversible. Uses the same filter helper as the list view and the ZIP
    download, so "delete what I'm looking at" can never match a different
    set than the table shows. A bad filter value (e.g. an unparseable
    time) is rejected with 422 before anything is deleted -- it must never
    silently degrade into "no filter", which would delete everything. A
    snapshot file that's missing or already gone is not an error.
    """
    from backend.app.db.models import SpeedRecord

    query = _filtered_speed_records_query(
        db, camera_id, vehicle_class, overspeed_only, start_time, end_time, speed_min, speed_max
    )
    records = [rec for rec, _ in query.all()]

    deleted_files = 0
    for rec in records:
        if not rec.snapshot_path:
            continue
        try:
            path = Path(rec.snapshot_path)
            if path.exists():
                path.unlink()
                deleted_files += 1
        except OSError:
            logger.exception("Failed to delete snapshot file %s for record %s", rec.snapshot_path, rec.id)

    record_ids = [rec.id for rec in records]
    for i in range(0, len(record_ids), DELETE_CHUNK_SIZE):
        chunk = record_ids[i:i + DELETE_CHUNK_SIZE]
        db.query(SpeedRecord).filter(SpeedRecord.id.in_(chunk)).delete(synchronize_session=False)
    db.commit()

    return {"deleted_records": len(record_ids), "deleted_snapshot_files": deleted_files}


@router.get("/speed-records/{record_id}/snapshot")
def get_speed_record_snapshot(
    record_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    """FR-16: snapshots are served only through an authenticated endpoint."""
    from backend.app.db.models import SpeedRecord

    rec = db.query(SpeedRecord).filter(SpeedRecord.id == record_id).first()
    if rec is None:
        raise HTTPException(status_code=404, detail="Speed record not found")
    if not rec.snapshot_path or not Path(rec.snapshot_path).exists():
        raise HTTPException(status_code=404, detail="No snapshot stored for this record")
    return FileResponse(rec.snapshot_path, media_type="image/jpeg")


def _utc_iso(value: datetime.datetime | None) -> str | None:
    """Timestamps are stored as naive UTC (same as created_at); the explicit
    "Z" is what lets a browser convert them to the viewer's local time --
    without it, JS would read the bare string as already-local."""
    return value.isoformat() + "Z" if value is not None else None


def _parse_time_param(name: str, value: str) -> datetime.datetime:
    """Parse an ISO 8601 filter value into naive UTC, to compare against the
    stored timestamps. A value with an offset or "Z" is converted; a bare
    one is taken as already UTC."""
    try:
        parsed = datetime.datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"{name} must be an ISO 8601 datetime, got {value!r}")
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return parsed
