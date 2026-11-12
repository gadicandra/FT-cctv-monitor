# Pilot Deployment Guide (single camera, internal/trusted network)

This is for running the DTNTF pilot for real, on a server reachable by
the team over the campus network — not for a public/commercial
deployment (see `PRD.md` Section 19.1 on the YOLO AGPL licensing
question, and Section 15 generally, before that conversation).

It assumes you already have: the app running locally per
`docs/quickstart.md`, and the real RTSP camera credentials from
`docs/progress.md`'s M1.6 section.

## 1. What "pilot-ready" means here, and what it doesn't

Done, as of this guide:
- Every API endpoint except `/api/auth/login` and `/api/health` requires
  a logged-in session (FR-25 applied broadly — see `CLAUDE.md`'s current
  milestone note for why this isn't full FR-26 role-based authorization).
- CORS no longer defaults to `allow_origins=["*"]`.
- RTSP credentials never touch the database or logs (`credential_ref` +
  an environment variable — Section 3 below).
- `/api/auth/login` is rate-limited (PRD Section 15.2): 5 failed attempts
  against a given username within 5 minutes locks that username out
  (HTTP 429 with `Retry-After`) until the window passes or a correct
  login resets it. In-memory, per-process — resets on restart, which is
  fine at this pilot's scale (see
  `backend/app/services/rate_limit_service.py`'s docstring for why it's
  keyed by username rather than by IP).

Still **not** done, and genuinely blocking before you'd call this
"production" rather than "pilot":
- **No GPS-validated accuracy numbers exist.** `CLAUDE.md`'s "Calibration
  debt" section is explicit: PRD Section 17.1 wants a minimum of 10 (25+
  ideally) GPS-logged passes across a speed range and both directions.
  Zero exist. Do not quote any speed number from this system as accurate
  to anyone outside the pilot team until this is done.
- **The RTSP camera has no real calibration yet** (1280x720, distinct
  from every prior video) — see `docs/progress.md`'s M1.6 section.
  Calibrate it through the wizard (`docs/calibration_guide.md`) before
  expecting real speed numbers from it.
- Retention cleanup (`scripts/run_retention_cleanup.py`) needs the cron
  entry in Section 5 below — it does nothing on its own.

## 2. Reverse proxy + HTTPS

PRD Section 15.2: "HTTPS in any non-local deployment." The app itself
(`uvicorn`) speaks plain HTTP; put a reverse proxy in front of it that
terminates TLS. [Caddy](https://caddyserver.com/) is the least fuss for
a single-server pilot — one file, automatic certificate handling.

### Option A — you have a real hostname pointed at this server

```caddyfile
# /etc/caddy/Caddyfile
dtntf-pilot.your-campus-domain.example {
    reverse_proxy 127.0.0.1:8000
}
```

Caddy gets and renews a real Let's Encrypt certificate automatically.
Requires port 80/443 reachable from the internet for the ACME challenge
(or your campus's internal CA / ACME server, if it has one — ask
whoever runs campus DNS/PKI).

### Option B — internal-IP-only access, no public hostname

```caddyfile
# /etc/caddy/Caddyfile
10.2.10.X:443 {
    tls internal
    reverse_proxy 127.0.0.1:8000
}
```

`tls internal` makes Caddy mint its own local CA and a certificate for
that IP — browsers will warn once until you trust that CA (Caddy prints
instructions), which is normal and expected for an internal-only pilot.

### Running Caddy + the app

```bash
sudo apt install caddy   # or see caddyserver.com/docs/install
sudo systemctl reload caddy

# the app itself, behind the proxy, bound to localhost only:
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Bind uvicorn to `127.0.0.1`, not `0.0.0.0` — the only thing that should
reach it directly is the reverse proxy on the same machine. Consider a
systemd unit (or your team's preferred process supervisor) instead of
running `uvicorn` in a terminal, so it survives a reboot/crash.

## 3. Environment variables

Put these in `<repo>/.env` (`cp env.example .env && chmod 600 .env`). The
app, every script and the cron jobs load it themselves at start-up
(`backend/app/__init__.py`), so cron needs no extra setup. It is gitignored —
never commit it. A value set in the real environment (systemd `Environment=`,
`export`) takes precedence over the file. Restart the app after editing it.

| Variable | Purpose | Example |
|---|---|---|
| `DTNTF_RTSP_TOKEN` | The RTSP camera's credential, referenced by a camera's `credential_ref` — never stored in the DB or logged (Section 15.1) | the token from the real `rtsps://...` URL |
| `SNAPSHOT_STORAGE_DIR` | Where overspeed snapshots are written — must be outside the repo and outside the web root (FR-16) | `/var/lib/smart-cctv-monitor/snapshots` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated origins allowed to call the API cross-origin. Leave unset/empty if the frontend is only ever served from this same app (the default — see `backend/app/main.py`) | (usually leave unset) |

When adding the RTSP camera through the Admin UI, its **Source URL**
field should be the template with the placeholder, not the raw secret:

```
rtsps://10.2.10.70:7441/{credential}?enableSrtp
```

and **Credential Ref** should be `DTNTF_RTSP_TOKEN` (the environment
variable name, not the token itself).

## 4. First-run setup

```bash
# 1. Apply migrations
cd backend && ../.venv/bin/python -m alembic upgrade head && cd ..

# 2. Create the (only) admin account -- interactive, password hidden
.venv/bin/python scripts/create_admin.py --username <your-team's-chosen-username>

# 3. Start the app (see Section 2 for the systemd/proxy version)
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Log in at `https://<your-host>/login.html`, add the DTNTF camera
(Section 3's URL template), and calibrate it for real through the wizard
before starting it.

## 5. Data retention cron job

`scripts/run_retention_cleanup.py` does not schedule itself. Add it to
the crontab of whichever user runs the app:

```
# Daily at 3am
0 3 * * * cd /path/to/smart-cctv-monitor && /path/to/.venv/bin/python scripts/run_retention_cleanup.py >> /var/log/smart-cctv-retention.log 2>&1
```

### Database backup

The database runs in WAL mode, so back it up with the script, not a plain
file copy (which can miss data still in the WAL file). It also does not
schedule itself:

```
# Daily at 2am; keeps 30 days in ~/.smart-cctv-monitor/db-backups
0 2 * * * /path/to/.venv/bin/python /path/to/smart-cctv-monitor/scripts/backup_database.py
```

`SMART_CCTV_DB_PATH` moves the database and `SMART_CCTV_BACKUP_DIR` the
backups; set them in the environment of both the app and the cron job.

## 6. Network placement

PRD Section 15.2: "Cameras should sit on a network segment not routable
from the internet. The backend reaches them; nothing else does." Confirm
with whoever runs the campus network that the RTSP camera's segment
(`10.2.10.0/24`) is not internet-routable, independent of anything this
app does.
