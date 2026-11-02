# Smart CCTV Vehicle Speed Monitor

See `PRD.md` for the specification and `CLAUDE.md` for project conventions.

Estimates vehicle speed from CCTV video: YOLO11n detection + ByteTrack
tracking, homography calibration, and timing between two reference lines.
FastAPI + SQLite backend, vanilla HTML/CSS/JS admin UI (cameras, calibration
wizard, live view, speed records with filters, snapshot ZIP and Excel
export, retention settings). Not yet validated against GPS ground truth, so
do not quote accuracy figures (see `CLAUDE.md`, "Calibration debt").

Docs: `docs/quickstart.md` (run locally), `docs/pilot_deployment_guide.md`
(server), `docs/calibration_guide.md`, `docs/progress.md` (history).

## Environment setup

Python 3.11 or 3.12 required (not 3.13).

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 1. Install torch and torchvision first

Not pinned in `pyproject.toml` on purpose: the CPU and CUDA wheels for a
given torch version carry the *same* version string (e.g. `2.14.0`) but come
from different package indexes. A bare `pip install torch` on this machine
resolved to the CUDA 13.0 build even though there is no GPU present -- so
"pin the version" doesn't actually pin the build. Install explicitly for
your machine, **before** the step below, so `ultralytics` doesn't pull in a
default build for you:

**CPU only (no NVIDIA GPU present):**

```bash
pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cpu
```

**NVIDIA GPU, CUDA 13.0 class (RTX 3060 / A2000 / T4 and similar):**

```bash
pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130
```

Check which build you actually got:

```bash
python3 -c "import torch; print(torch.__version__)"
```

A version string ending in `+cpu` is the CPU build; ending in `+cu130` (or
similar) is a CUDA build. Verify against the current options at
https://pytorch.org/get-started/locally/ before installing, since index URLs
change as new CUDA branches ship.

### 2. Install everything else

```bash
pip install -e .
```

This installs the versions pinned in `pyproject.toml`. Since torch is
already installed from step 1, pip will leave it alone rather than
resolving its own default build.


## Hak cipta dan lisensi

Hak Cipta (c) 2026 [ZaiskyDNA](https://github.com/ZaiskyDNA). Seluruh hak
dilindungi -- lihat `LICENSE`. Komponen pihak ketiga (termasuk Ultralytics
YOLO yang berlisensi AGPL-3.0) tetap di bawah lisensinya sendiri; lihat
`THIRD_PARTY_NOTICES.md`. Persiapan pendaftaran hak cipta (program komputer,
DJKI): `docs/hak_cipta/panduan_pendaftaran.md`.
