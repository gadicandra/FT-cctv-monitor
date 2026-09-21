# Quickstart

Everything below assumes you're in the repo root
(`smart-cctv-monitor/`).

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

## 2. Download model weights

```bash
python scripts/download_model.py
```

Saves to `models/yolo11n.pt`. Always pass the path explicitly in code — do
not rely on Ultralytics' default download-into-cwd behavior.

## 3. Get a video and a camera config

Videos live in `datasets/videos/` (never committed — see `.gitignore`). A
calibrated camera config already exists at `configs/cameras/dtntf.json` for
`datasets/videos/Video_DTNTF_2.mp4`. Its calibration distance
(`world_height_m=26.25`) is physically measured on-site, but accuracy has
not yet been validated against GPS ground-truth passes — see `CLAUDE.md`'s
"Calibration debt" section before treating any speed number it produces
as independently validated.

## 4. Run the offline pipeline (no server)

```bash
python scripts/run_speed.py configs/cameras/dtntf.json --no-display
```

Reads `source_videos` out of the config itself (no separate video argument),
runs detection + tracking + line-crossing speed estimation, and writes a
speed-records CSV (`--csv-output` to override the default path).
`scripts/run_offline.py --help` covers the detection/tracking-only
pipeline (no calibration, no speed estimation, takes a video path
directly) if you just want to sanity-check detection on a new clip.

## 5. Run the web server (M1.1+)

```bash
source .venv/bin/activate
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

`backend/app/main.py`'s app factory owns one `WorkerManager` for the whole
process — M1 runs exactly one camera at a time (FR-22).

### Testing the API via `/docs`

Open **http://127.0.0.1:8000/docs** — FastAPI's interactive Swagger UI,
every endpoint listed and directly runnable with "Try it out."

1. **`POST /api/cameras/start`** — body:
   ```json
   {"config_path": "configs/cameras/dtntf.json"}
   ```
   `config_path` is relative to the repo root. Returns
   `{"status": "started", "camera_name": "DTNTF"}` immediately — model
   loading and calibration happen in a background thread, so a `200` here
   does not yet guarantee the camera is actually running. Poll
   `GET /api/cameras/status` to confirm (`"status": "running"` once the
   model's loaded, `"status": "error"` with an `error_message` if
   calibration or the video file failed).
2. **`GET /api/cameras/stream`** — open this URL directly in a browser tab
   (not through Swagger, which can't render a multipart MJPEG response):
   `http://127.0.0.1:8000/api/cameras/stream`. Shows the live annotated
   feed — bounding boxes, track IDs, class + confidence, entry/exit lines,
   dual FPS overlay. `404` if no camera is running.
3. **`GET /api/speed-records`** — returns `{"items": [...], "total": N,
   "camera_status": "..."}`. Records accumulate as vehicles complete the
   measurement zone; poll it while the stream is running to watch them
   appear. In-memory only for M1 — nothing persists across a restart
   (Section 12 persistence is M1.2).
4. **`GET /api/cameras/status`** — `{"status": ..., "fps": ...,
   "frames_processed": ..., "speed_records_count": ..., "error_message":
   ...}`. `fps` is a 30-frame moving average of processing throughput, not
   the video's own frame rate.
5. **`POST /api/cameras/stop`** — idempotent; always returns
   `{"status": "stopped"}`, even if nothing was running. The stream tab's
   response ends (not a plugin/hang — the multipart body just closes), and
   a subsequent `GET /api/cameras/status` reports `{"status":
   "no_camera"}`.

`GET /api/health` → `{"status": "ok"}` if you just want to confirm the
server is up.

## Troubleshooting

- **`404 Config file not found`** from `/api/cameras/start` — `config_path`
  is resolved relative to the repo root the server was launched from, not
  to `backend/`.
- **Stream tab shows a broken image icon immediately** — no camera is
  running yet (`GET /api/cameras/stream` 404s until `start` succeeds); hit
  start first, or check `/api/cameras/status` for an `error` state.
- **`ModuleNotFoundError` for `fastapi`/`ultralytics`/`cv2`** — you're not
  running inside `.venv`; re-run `source .venv/bin/activate`, or invoke
  `.venv/bin/python3 -m uvicorn ...` directly.
