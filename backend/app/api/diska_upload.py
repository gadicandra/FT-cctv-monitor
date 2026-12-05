# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Upload large videos to DISKA from the browser. Logged-in only.

The browser slices the file and sends one 50 MB chunk per request; this
server relays each chunk to DISKA (Nextcloud chunked upload v2) with the app
password from .env, which never reaches the browser. Nothing is written to
this computer's disk. A failed or interrupted upload resumes: /begin returns
the chunks DISKA already holds and the page skips them.
"""
import math

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.app.api.dependencies import get_current_user, require_developer
from backend.app.services.diska_client import CHUNK_BYTES, MAX_CHUNKS, DiskaClient, DiskaConfig, DiskaError

router = APIRouter(prefix="/api/diska/upload", tags=["diska-upload"], dependencies=[Depends(require_developer)])

class UploadTarget(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=0)
    last_modified: int = Field(ge=0)  # browser File.lastModified, ms
    folder: str | None = Field(None, max_length=1024)

def _client() -> DiskaClient:
    try:
        return DiskaClient(DiskaConfig.from_env())
    except DiskaError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None

def _fail(e: DiskaError):
    # 502: DISKA said no. The message carries the folder-relative path and
    # the HTTP status, never the URL or password.
    raise HTTPException(status_code=502, detail=str(e)) from None

def _target(client: DiskaClient, t: UploadTarget) -> tuple[str, str]:
    """(destination path, upload key). Rejects names and folders that could
    climb out of the DISKA account root."""
    if "/" in t.name or "\\" in t.name or t.name in (".", ".."):
        raise HTTPException(status_code=422, detail="invalid file name")
    folder = (t.folder or client.config.input_dir).strip().strip("/")
    if not folder or any(seg in ("", ".", "..") for seg in folder.split("/")):
        raise HTTPException(status_code=422, detail="invalid folder")
    if math.ceil(t.size / CHUNK_BYTES) > MAX_CHUNKS:
        raise HTTPException(status_code=422, detail="file too large")
    dest = f"{folder}/{t.name}"
    return dest, client.upload_key(dest, t.size, t.last_modified)

@router.get("/config")
def config() -> dict:
    """Default folder and chunk size -- never the user or password."""
    try:
        cfg = DiskaConfig.from_env()
    except DiskaError as e:
        return {"configured": False, "detail": str(e)}
    return {"configured": True, "folder": cfg.input_dir, "chunk_bytes": CHUNK_BYTES}

@router.post("/check")
def check(folder: str | None = None) -> dict:
    client = _client()
    target = (folder or client.config.input_dir).strip("/")
    try:
        files, folders = client.list_dir(target)
    except DiskaError as e:
        _fail(e)
    return {"folder": target, "files": len(files), "folders": len(folders)}

@router.post("/begin")
def begin(t: UploadTarget) -> dict:
    client = _client()
    dest, key = _target(client, t)
    folder = dest.rsplit("/", 1)[0]
    try:
        files, _ = client.list_dir(folder)
        if any(f.path == dest and f.size == t.size for f in files):
            return {"exists": True, "chunks": {}}
        client.check_room(folder, t.size)
        have = client.begin_upload(dest, key)
    except DiskaError as e:
        _fail(e)
    return {"exists": False, "chunks": have}

@router.put("/chunk")
async def chunk(request: Request, name: str, size: int, last_modified: int, index: int,
                folder: str | None = None) -> dict:
    client = _client()
    dest, key = _target(client, UploadTarget(name=name, size=size, last_modified=last_modified, folder=folder))
    expected = min(CHUNK_BYTES, size - index * CHUNK_BYTES)
    if index < 0 or expected <= 0:
        raise HTTPException(status_code=422, detail="invalid chunk index")
    data = await request.body()
    if len(data) != expected:
        raise HTTPException(status_code=422, detail=f"chunk {index} is {len(data)} bytes, expected {expected}")
    try:
        client.put_chunk(dest, key, index, data, size)
    except DiskaError as e:
        _fail(e)
    return {"ok": True}

@router.post("/finish")
def finish(t: UploadTarget) -> dict:
    client = _client()
    dest, key = _target(client, t)
    try:
        client.finish_upload(dest, key, t.size, t.last_modified // 1000 or None)
    except DiskaError as e:
        _fail(e)
    return {"ok": True, "path": dest}
