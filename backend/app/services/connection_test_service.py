# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FR-02: test a camera's connection before saving it.

Uses ffprobe as a subprocess (the same tool used to inspect video files
relies on) rather than cv2.VideoCapture, because classifying *why* a
stream failed to open (auth vs. unreachable vs. timeout) needs the
underlying FFmpeg error text, which OpenCV's Python bindings don't expose
-- ffprobe prints it to stderr directly.
"""
import subprocess

from backend.app.services.rtsp_credential_service import CredentialResolutionError, resolve_rtsp_url
from vision.video.capture import VideoFileCapture, VideoOpenError

DEFAULT_TIMEOUT_SECONDS = 15

# Text FFmpeg/ffprobe actually prints for each failure class. Matched
# case-insensitively against stderr.
#
# NOTE on auth_failed: tested live against the real DTNTF UniFi Protect
# camera (2026-09-25) with a deliberately wrong token. UniFi's RTSPS does
# NOT send a standard RTSP 401 Unauthorized -- a bad credential manifests
# as "IO error: Connection timed out" at the TLS layer, indistinguishable
# from a genuine network timeout at this protocol level. The patterns
# below still check for a real "401"/"Unauthorized" in case another
# camera brand does send one, but for UniFi Protect specifically, a wrong
# credential will be reported as "timeout", not "auth_failed" -- a real
# limitation of what this camera's protocol exposes, not a gap in this
# code (observed against a real UniFi Protect camera).
UNREACHABLE_PATTERNS = (
    "no route to host",
    "connection refused",
    "network is unreachable",
    "name or service not known",
    "host is down",
    "could not resolve host",
)
AUTH_FAILED_PATTERNS = (
    "401",
    "unauthorized",
    "403 forbidden",
)


def test_camera_connection(
    source_type: str,
    source_url: str,
    credential_ref: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict:
    """Returns {"result": "ok"|"auth_failed"|"unreachable"|"timeout", ...}.
    An "ok" result also carries "width", "height", "fps". Never raises --
    every failure mode is a classified result, not an exception, because
    FR-02 explicitly forbids a generic error.
    """
    if source_type == "file":
        return _test_file_connection(source_url)
    if source_type == "rtsp":
        return _test_rtsp_connection(source_url, credential_ref, timeout_seconds)
    return {"result": "unreachable", "detail": f"Unknown source_type: {source_type!r}"}


def _test_file_connection(source_url: str) -> dict:
    try:
        with VideoFileCapture(source_url) as cap:
            width, height = cap.resolution
            fps = cap.fps
    except (FileNotFoundError, VideoOpenError) as e:
        return {"result": "unreachable", "detail": str(e)}
    return {"result": "ok", "width": width, "height": height, "fps": fps}


def _test_rtsp_connection(source_url: str, credential_ref: str | None, timeout_seconds: float) -> dict:
    try:
        resolved_url = resolve_rtsp_url(source_url, credential_ref)
    except CredentialResolutionError as e:
        return {"result": "unreachable", "detail": str(e)}

    cmd = [
        "ffprobe", "-v", "error", "-rtsp_transport", "tcp",
        "-timeout", str(int(timeout_seconds * 1_000_000)),
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate",
        "-of", "default=noprint_wrappers=1",
        resolved_url,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_seconds + 2)
    except subprocess.TimeoutExpired:
        return {"result": "timeout"}

    if proc.returncode == 0:
        return _parse_ffprobe_success(proc.stdout)

    stderr_lower = proc.stderr.lower()
    if any(pattern in stderr_lower for pattern in AUTH_FAILED_PATTERNS):
        return {"result": "auth_failed"}
    if any(pattern in stderr_lower for pattern in UNREACHABLE_PATTERNS):
        return {"result": "unreachable"}
    # Everything else -- including UniFi Protect's bad-credential timeout,
    # see the module docstring -- is reported as a timeout rather than
    # inventing a fifth bucket FR-02 doesn't ask for.
    return {"result": "timeout"}


def _parse_ffprobe_success(stdout: str) -> dict:
    fields = dict(line.split("=", 1) for line in stdout.strip().splitlines() if "=" in line)
    fps = None
    if "/" in fields.get("r_frame_rate", ""):
        num, den = fields["r_frame_rate"].split("/")
        if float(den) != 0:
            fps = round(float(num) / float(den), 2)
    return {
        "result": "ok",
        "width": int(fields["width"]) if "width" in fields else None,
        "height": int(fields["height"]) if "height" in fields else None,
        "fps": fps,
    }
