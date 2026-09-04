# Smart CCTV Vehicle Speed Monitor — Production Deployment & Operational Guide

Guide for deploying and verifying the **Smart CCTV Vehicle Speed Monitor** platform in production and offline edge environments.

---

## 📌 1. Prerequisites & Environment Setup

- **Python Runtime**: `Python 3.11` or `3.12` (Python 3.13 is explicitly unsupported).
- **Virtual Environment**: Isolated `.venv` required.
- **Deep Learning Framework**: PyTorch `2.14.0` + torchvision `0.29.0` (installed according to machine hardware target).

### Setup Commands

```bash
# 1. Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install PyTorch & torchvision based on target architecture:

# For CPU-only deployments (no NVIDIA GPU present):
pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cpu

# For NVIDIA CUDA 13.0 class deployments:
pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130

# 3. Install core dependencies pinned in pyproject.toml
pip install -e .
```

---

## 🧪 2. Quality Assurance & Build Verification Suite

Execute the local verification suite prior to committing or deploying any updates:

```bash
# 1. Activate virtual environment
source .venv/bin/activate

# 2. Run unit test suite
python -m unittest discover tests

# 3. Check Python syntax compilation across modules and scripts
python -m py_compile vision/*.py vision/*/*.py scripts/*.py tests/*.py

# 4. Verify pipeline entry point CLI argument parser
python scripts/run_offline.py --help
```

> ⚠️ **Zero Tolerance Policy**: Do not deploy if any unit test fails or if syntax compilation returns non-zero status.

---

## 🚀 3. Pipeline Execution & Deployment

### Step A: Download Pretrained COCO Weights

Download official YOLO11n weights into the local `models/` directory:

```bash
python scripts/download_model.py
```

### Step B: Run Offline Detection Pipeline

Process video streams frame-by-frame with vehicle detection annotations and dual FPS readouts:

```bash
# Headless production execution (writes annotated output video without GUI display)
python scripts/run_offline.py datasets/videos/video1_dev.mp4 \
    --output outputs/processed_videos/video1_dev_annotated.mp4 \
    --no-display

# Interactive mode (displays real-time OpenCV window, press 'q' to stop)
python scripts/run_offline.py datasets/videos/video1_dev.mp4 \
    --output outputs/processed_videos/video1_dev_annotated.mp4 \
    --display
```

---

## 📋 4. Production Smoke Test Checklist

Verify pipeline output against the following criteria:

- [ ] **Vehicle Class Filtering (FR-09)**:
  - Verify detection bounding boxes filter strictly to COCO IDs `2: car`, `3: motorcycle`, `5: bus`, `7: truck`. Non-vehicle objects must not be annotated.
- [ ] **Dual FPS Overlay Verification**:
  - Top-left corner overlay renders `Video FPS` (source recording rate) and `Processing FPS` (moving window average over 30 frames).
- [ ] **Coordinate & Boundary Clamping**:
  - Detection box labels remain fully inside frame boundaries even for objects near edges.
- [ ] **Headless & Display Mode Execution**:
  - Verification that `--no-display` flag works on headless Linux environments without X11/GUI display servers.

---

## 🔄 5. Rollback Procedure

If issues arise post-deployment:

```bash
# Revert main branch to previous stable commit
git revert HEAD
git push origin main
```

---

## 🛡️ 6. Repository Integrity & Security Policy

- **No Public Secrets**: `.env*` local configuration files must be excluded via `.gitignore`.
- **Zero Binary Blobs in Repository**: Pretrained weights (`models/*.pt`), raw video streams (`datasets/videos/`), and generated output MP4s/frames (`outputs/`) are ignored by `.gitignore`.
- **Pure Vision Boundary (FR-23)**: The `vision/` package contains pure computer vision algorithms with zero HTTP, database, or API server dependencies.
