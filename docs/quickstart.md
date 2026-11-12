# Quickstart

Everything below assumes you're in the repo root (`smart-cctv-monitor/`).
This is the **local development** run flow (`--reload`, plain HTTP,
`127.0.0.1`). For a real/shared deployment (reverse proxy, HTTPS, systemd,
retention cron), see `docs/pilot_deployment_guide.md` instead — read this
file first either way, since that guide assumes it.

## 1. Environment setup

Python 3.11 or 3.12 (not 3.13 — see `CLAUDE.md`). Full detail (why torch
isn't pinned in `pyproject.toml`, how to tell which build you got) is in
`README.md`; the short version:

```bash
python3 -m venv .venv
source .venv/bin/activate

# torch/torchvision first, build depends on your hardware — see README.md
pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cpu   # or cu130 for CUDA

# everything else (ultralytics, opencv, fastapi, uvicorn, ...), pinned in pyproject.toml
pip install -e .
```

If you already have a `.venv` from a previous setup, you don't need to
redo this — just `source .venv/bin/activate` (or use `.venv/bin/python`
directly without activating, which is what the rest of this guide does,
so a forgotten `activate` can't silently run the wrong Python).

## 2. Download model weights

```bash
.venv/bin/python scripts/download_model.py
```

Saves to `models/yolo11n.pt`. Always pass the path explicitly in code —
do not rely on Ultralytics' default download-into-cwd behavior.

## 3. Set up the database

SQLite, created at `backend/smart_cctv.db` on first migration. One-time
per machine (migrations are additive after that — re-run `upgrade head`
any time you pull changes that add a new migration file):

```bash
cd backend && ../.venv/bin/python -m alembic upgrade head && cd ..
```

## 4. Create an admin account

One-time per machine. There is no signup endpoint and no default account
ships in the repo — this script is the only way to create one.
Interactive, password hidden as you type:

```bash
.venv/bin/python scripts/create_admin.py --username <your-username>
```

Skip this if you already have an account on this machine's database
(check with `sqlite3 backend/smart_cctv.db "select username from
users;"`, or just try logging in).

## 5. Environment variables (`.env`)

Not needed if you're only working with the file-based test videos in
`datasets/videos/` — skip to Section 6.

Secrets and settings live in a `.env` file at the repo root, loaded
automatically by the server and every script (`backend/app/__init__.py`).
It is gitignored; never commit it.

```bash
cp env.example .env && chmod 600 .env
```

Then fill in what you need, e.g. the RTSP token for a real camera (the
variable name is the camera's **Credential ref**; the worker resolves it at
connection time, it is never stored in the database or logged — PRD §15.1):

```bash
DTNTF_RTSP_TOKEN=<the real token — ask whoever has it, never commit it>
```

Optional ones (`SNAPSHOT_STORAGE_DIR`, `CORS_ALLOWED_ORIGINS`, ...) are
listed, commented out, in `env.example`. Restart the server after editing
`.env`. A variable set in the real environment (`export`, systemd
`Environment=`) wins over the file.

## 6. Run the dev server

```bash
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

`--reload` watches the source tree and restarts the server on save —
convenient for development, don't use it for a real deployment (see the
pilot guide, which deliberately omits it). `backend/app/main.py`'s app
factory owns one `WorkerManager` for the whole process — M1 runs exactly
one camera at a time (FR-22).

## 7. Log in and add a camera

Every API endpoint except `POST /api/auth/login` and `GET /api/health`
requires a logged-in session (pilot-readiness auth pass, M1.6 addendum —
see `CLAUDE.md`).

1. Open **http://127.0.0.1:8000/** — redirects to `/login.html` if you're
   not logged in yet. Log in with the account from Section 4.
2. **Cameras** page → **+ Add camera**. For a file-based test camera, use
   a path under `datasets/videos/` as the source URL (e.g.
   `datasets/videos/Video_DTNTF_2.mp4`, source type `file`). For the real
   RTSP camera, use the `rtsps://10.2.10.70:7441/{credential}?enableSrtp`
   template with Credential Ref `DTNTF_RTSP_TOKEN` — see
   `docs/pilot_deployment_guide.md` Section 3.
3. **Calibrate** the camera through the wizard (`docs/calibration_guide.md`
   has the full walkthrough with screenshots — note its screenshots show
   the pre-redesign UI theme, but the steps/fields are unchanged) before
   starting it. A camera with no valid calibration returns HTTP 409
   (`calibration_required`) from start.
4. **Start monitoring** on the Cameras page, then check **Live View** for
   the annotated stream and **Speed Records** for results as vehicles
   complete the measurement zone.
   On Speed Records you can filter, download the matching snapshots as a
   ZIP, export the matching rows to Excel (**Export Excel**), or delete
   them (the delete button follows the active filters; with no filter it
   deletes every record).

### Using `/docs` instead of the UI

Open **http://127.0.0.1:8000/docs** for FastAPI's interactive Swagger UI
if you'd rather drive the API directly. You'll need to log in via
`POST /api/auth/login` first (Swagger's "Try it out" carries the session
cookie afterward) — everything else 401s without it. The one endpoint
that can't be exercised through Swagger is `GET /api/cameras/stream`
(multipart MJPEG, not something Swagger can render) — open that URL
directly in a browser tab instead.

## 8. Run the offline pipeline (no server, no DB, no auth)

For CV-only work (testing detection/tracking/speed-estimation changes
without the web app in the loop) — reads a camera config file directly,
bypassing the database entirely:

```bash
.venv/bin/python scripts/run_speed.py configs/cameras/dtntf.json --no-display
```

Runs detection + tracking + line-crossing speed estimation, writes a
speed-records CSV (`--csv-output` to override the default path). Its
calibration distance (`world_height_m=26.25`) is physically measured
on-site, but accuracy has not yet been validated against GPS
ground-truth passes — see `CLAUDE.md`'s "Calibration debt" section
before treating any speed number it produces as independently validated.

`scripts/run_offline.py --help` covers the detection/tracking-only
pipeline (no calibration, no speed estimation, takes a video path
directly) if you just want to sanity-check detection on a new clip.

## Troubleshooting

- **`ModuleNotFoundError` for `fastapi`/`ultralytics`/`cv2`** — you're not
  running inside `.venv`; use `.venv/bin/python` directly (as this guide
  does) rather than a bare `python`/`python3`, or `source
  .venv/bin/activate` first.
- **401 on almost everything, or redirected to `/login.html` in the
  browser** — expected if you're not logged in (Section 7). This also
  means `curl`ing the API directly needs a session cookie from
  `POST /api/auth/login` first.
- **`no such table` / similar SQLite errors on startup** — migrations
  haven't been applied yet; run Section 3.
- **Starting the RTSP camera fails with `Environment variable
  'DTNTF_RTSP_TOKEN' is not set (or is empty)`** — add it to `.env` and restart the server (Section 5)
  in the *same shell* that runs `uvicorn`, before starting it. Exporting
  it in a different terminal, or after the server's already running,
  doesn't reach the running process.
- **Calibration wizard shows `zone_distance_m` far off from what you
  physically measured** — re-check which number went into "World width"
  vs "World height"; see `CLAUDE.md`'s Known Issues for the exact bug
  this used to cause (fixed 2026-09-30, but worth knowing what the
  symptom looks like if a mis-entry happens again).
- **`POST /api/cameras/start` returns 409 `calibration_required`** — the
  camera has no active calibration yet; go through the wizard first
  (Section 7, step 3).
