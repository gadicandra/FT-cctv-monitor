# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Minimal WebDAV client for DISKA (UGM's Nextcloud), stdlib only (FR-31/FR-35).

DISKA logs in through SSO, so a program authenticates with a Nextcloud app
password (Personal settings -> Security -> Devices & sessions) over Basic
auth on /remote.php/dav/files/<user>/... (Nextcloud WebDAV docs).

Configuration comes only from the environment, never the database:

    DISKA_BASE_URL       https://diska.ugm.ac.id/remote.php/dav/files/<user>
    DISKA_USER           <user>
    DISKA_APP_PASSWORD   the app password
    DISKA_INPUT_DIR      AmbassadorSHE/Penangkapan Kecepatan/Video CCTV
    DISKA_OUTPUT_DIR     AmbassadorSHE/Penangkapan Kecepatan/Hasil Penangkapan

Nothing here logs or raises with a URL that carries the password -- only
folder-relative paths.
"""
import base64
import datetime
import hashlib
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path

DAV_NS = "{DAV:}"
REQUEST_TIMEOUT_SECONDS = 60
VIDEO_EXTENSIONS = (".mp4", ".mkv", ".mov", ".avi")
# Nextcloud chunked upload v2: chunks 5 MB-5 GB (last may be smaller),
# numbered 1-10000. 50 MB keeps a failed chunk cheap to resend.
CHUNK_BYTES = 50 * 1024 * 1024
MAX_CHUNKS = 10000
CHUNK_ATTEMPTS = 4
# MOVE .file assembles the whole file server-side before it answers.
MOVE_TIMEOUT_SECONDS = 30 * 60

class DiskaError(Exception):
    """A DISKA request failed, or DISKA is not configured."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status

@dataclass(frozen=True)
class DiskaConfig:
    base_url: str
    user: str
    app_password: str
    input_dir: str
    output_dir: str

    @classmethod
    def from_env(cls) -> "DiskaConfig":
        names = ["DISKA_BASE_URL", "DISKA_USER", "DISKA_APP_PASSWORD", "DISKA_INPUT_DIR", "DISKA_OUTPUT_DIR"]
        missing = [n for n in names if not os.environ.get(n)]
        if missing:
            raise DiskaError(f"DISKA is not configured: set {', '.join(missing)}")
        return cls(*(os.environ[n] for n in names))

@dataclass(frozen=True)
class RemoteFile:
    path: str  # relative to the configured base, e.g. "Folder/Video CCTV/x.mp4"
    etag: str
    size: int
    modified: datetime.datetime | None

def _quote_path(path: str) -> str:
    # Folder names have spaces ("Penangkapan Kecepatan"); each segment is
    # percent-encoded, the separators are not.
    return "/".join(urllib.parse.quote(seg, safe="") for seg in path.strip("/").split("/") if seg)

class DiskaClient:
    def __init__(self, config: DiskaConfig, opener=urllib.request.urlopen) -> None:
        self.config = config
        self._opener = opener
        token = base64.b64encode(f"{config.user}:{config.app_password}".encode()).decode()
        self._auth = f"Basic {token}"
        self._base_path = urllib.parse.urlparse(config.base_url.rstrip("/")).path

    def url(self, path: str) -> str:
        # A trailing slash marks a collection and must survive quoting.
        tail = "/" if path.endswith("/") else ""
        return f"{self.config.base_url.rstrip('/')}/{_quote_path(path)}{tail}"

    def stream_url(self, path: str) -> str:
        """URL for FFmpeg with the credentials embedded -- FFmpeg sends them
        as Basic auth (FFmpeg http protocol docs). In memory only."""
        parsed = urllib.parse.urlparse(self.url(path))
        user = urllib.parse.quote(self.config.user, safe="")
        password = urllib.parse.quote(self.config.app_password, safe="")
        return parsed._replace(netloc=f"{user}:{password}@{parsed.netloc}").geturl()

    def _request(self, method: str, path: str, data: bytes | None = None, headers: dict | None = None,
                 url: str | None = None, timeout: float = REQUEST_TIMEOUT_SECONDS):
        """path doubles as the error label; url overrides the target (the
        chunk-upload endpoint lives outside the files base)."""
        req = urllib.request.Request(url or self.url(path), data=data, method=method)
        req.add_header("Authorization", self._auth)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            return self._opener(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            raise DiskaError(f"{method} {path!r} failed: HTTP {e.code}", e.code) from None
        except urllib.error.URLError as e:
            raise DiskaError(f"{method} {path!r} failed: {e.reason}") from None
        except OSError as e:  # socket timeout / reset mid-body
            raise DiskaError(f"{method} {path!r} failed: {e}") from None

    def list_dir(self, path: str, url: str | None = None) -> tuple[list[RemoteFile], list[str]]:
        """PROPFIND Depth 1: (files, subfolders) directly inside path."""
        body = (
            b'<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop>'
            b"<d:getetag/><d:getcontentlength/><d:getlastmodified/><d:resourcetype/>"
            b"</d:prop></d:propfind>"
        )
        with self._request("PROPFIND", path + "/", body, {"Depth": "1", "Content-Type": "application/xml"}, url=url) as resp:
            # defusedxml is not a dependency; stdlib ElementTree with this
            # venv's expat (>= 2.4.1) is protected against entity expansion.
            root = ET.fromstring(resp.read())

        base = urllib.parse.unquote(self._base_path).rstrip("/")
        files, folders = [], []
        for response in root.iter(f"{DAV_NS}response"):
            # hrefs come back percent-encoded and absolute (/remote.php/...).
            href = urllib.parse.unquote(response.findtext(f"{DAV_NS}href", ""))
            rel = href[len(base):].strip("/") if href.startswith(base) else href.strip("/")
            if rel == path.strip("/"):
                continue  # the folder itself
            prop = response.find(f"{DAV_NS}propstat/{DAV_NS}prop")
            if prop is None:
                continue
            if prop.find(f"{DAV_NS}resourcetype/{DAV_NS}collection") is not None:
                folders.append(rel)
                continue
            modified = prop.findtext(f"{DAV_NS}getlastmodified")
            files.append(RemoteFile(
                path=rel,
                etag=(prop.findtext(f"{DAV_NS}getetag") or "").strip('"'),
                size=int(prop.findtext(f"{DAV_NS}getcontentlength") or 0),
                modified=parsedate_to_datetime(modified).replace(tzinfo=None) if modified else None,
            ))
        return files, folders

    def list_videos(self, path: str) -> list[RemoteFile]:
        files, _ = self.list_dir(path)
        return sorted((f for f in files if f.path.lower().endswith(VIDEO_EXTENSIONS)), key=lambda f: f.path)

    def make_dir(self, path: str) -> None:
        """MKCOL; an existing folder (405) is fine."""
        try:
            with self._request("MKCOL", path + "/"):
                pass
        except DiskaError as e:
            if "HTTP 405" not in str(e):
                raise

    def upload(self, path: str, content: bytes, content_type: str) -> None:
        # The parent folder must already exist. Nextcloud's newer
        # X-NC-WebDAV-AutoMkcol header is not in 29.0.16 (DISKA's version):
        # measured against 29.0.16, PUT with it into a missing folder -> 404.
        self.make_dir(path.rsplit("/", 1)[0])
        with self._request("PUT", path, content, {"Content-Type": content_type}):
            pass

    def delete(self, path: str) -> None:
        with self._request("DELETE", path):
            pass

    def _uploads_root(self) -> str:
        base = self.config.base_url.rstrip("/")
        if "/remote.php/dav/files/" not in base:
            raise DiskaError("chunked upload needs DISKA_BASE_URL in the form .../remote.php/dav/files/<user>")
        return base.replace("/remote.php/dav/files/", "/remote.php/dav/uploads/", 1)

    def _send(self, method: str, label: str, url: str, data=None, headers=None, sleep=time.sleep) -> None:
        """One request, retried on network errors and 5xx (DISKA drops ~1 in
        3 connections); a 4xx (auth, quota, missing folder) fails at once."""
        for attempt in range(CHUNK_ATTEMPTS):
            try:
                with self._request(method, label, data, headers, url=url):
                    return
            except DiskaError as e:
                retryable = e.status is None or e.status >= 500 or e.status in (408, 423, 429)
                if not retryable or attempt == CHUNK_ATTEMPTS - 1:
                    raise
                sleep(2 ** attempt)

    def _remote_size(self, remote_dir: str, dest: str) -> int | None:
        files, _ = self.list_dir(remote_dir)
        return next((f.size for f in files if f.path == dest), None)

    def upload_file(self, local: str | Path, remote_dir: str, chunk_bytes: int = CHUNK_BYTES,
                    progress=None, sleep=time.sleep) -> bool:
        """Upload a (large) file into remote_dir with Nextcloud chunked upload
        v2: MKCOL an upload folder, PUT numbered chunks, MOVE .file to the
        destination. Resumable: the upload folder name is derived from the
        destination, size and mtime, so re-running after a failure skips the
        chunks DISKA already has. Returns False if remote_dir already holds a
        file of that name and size (nothing sent)."""
        local = Path(local)
        st = local.stat()
        size = st.st_size
        dest = f"{remote_dir.strip('/')}/{local.name}"
        if self._remote_size(remote_dir, dest) == size:
            return False
        n = max(1, math.ceil(size / chunk_bytes))
        if n > MAX_CHUNKS:
            raise DiskaError(f"{local.name}: {n} chunks exceeds {MAX_CHUNKS}; use a bigger chunk size")

        key = hashlib.sha256(f"{dest}|{size}|{st.st_mtime_ns}|{chunk_bytes}".encode()).hexdigest()[:32]
        folder = f"{self._uploads_root()}/netra-{key}"
        label = f"upload of {local.name}"
        headers = {"Destination": self.url(dest), "OC-Total-Length": str(size)}
        try:
            self._send("MKCOL", label, folder + "/", headers={"Destination": headers["Destination"]}, sleep=sleep)
        except DiskaError as e:
            if e.status != 405:  # 405 = folder exists: resuming
                raise
        chunks, _ = self.list_dir(label, url=folder + "/")
        have = {f.path.rsplit("/", 1)[-1]: f.size for f in chunks}

        with open(local, "rb") as fh:
            for i in range(n):
                name, offset = f"{i + 1:05d}", i * chunk_bytes
                length = min(chunk_bytes, size - offset)
                if have.get(name) != length:
                    fh.seek(offset)
                    self._send("PUT", label, f"{folder}/{name}", fh.read(length), headers, sleep=sleep)
                if progress:
                    progress(offset + length, size)

        try:
            with self._request("MOVE", label, headers=headers | {"X-OC-Mtime": str(int(st.st_mtime))},
                               url=f"{folder}/.file", timeout=MOVE_TIMEOUT_SECONDS):
                pass
        except DiskaError:
            # The server may have finished assembling after our side gave up.
            if self._remote_size(remote_dir, dest) != size:
                raise
        return True
