# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Simple in-memory login rate limiter (PRD Section 15.2: "Rate-limit the
login endpoint").

Single-process, in-memory -- appropriate for this pilot's single uvicorn
worker; resets on restart, which is an acceptable tradeoff for the scale
this is built for. Keyed by the attempted username, not by IP: the app
sits behind a reverse proxy (docs/pilot_deployment_guide.md), so the IP
Starlette sees is the proxy's, not the real client's, unless
X-Forwarded-For is trusted (which introduces its own spoofing risk).
Rate-limiting the account being attacked side-steps that entirely and
directly protects against password-guessing against a known username.
"""
import threading
import time

MAX_LOGIN_ATTEMPTS = 5
LOGIN_ATTEMPT_WINDOW_SECONDS = 300  # 5 minutes

_lock = threading.Lock()
_failed_attempts: dict[str, list[float]] = {}


def check_rate_limit(username: str, now: float | None = None) -> float | None:
    """None if this username may attempt a login right now, otherwise the
    number of seconds until it may try again."""
    now = now if now is not None else time.time()
    with _lock:
        attempts = [t for t in _failed_attempts.get(username, []) if now - t < LOGIN_ATTEMPT_WINDOW_SECONDS]
        _failed_attempts[username] = attempts
        if len(attempts) < MAX_LOGIN_ATTEMPTS:
            return None
        oldest = attempts[0]
        return max(0.0, LOGIN_ATTEMPT_WINDOW_SECONDS - (now - oldest))


def record_failed_attempt(username: str, now: float | None = None) -> None:
    now = now if now is not None else time.time()
    with _lock:
        _failed_attempts.setdefault(username, []).append(now)


def reset_attempts(username: str) -> None:
    """Called on a successful login -- proving you know the password
    clears any accumulated failures against this username."""
    with _lock:
        _failed_attempts.pop(username, None)
