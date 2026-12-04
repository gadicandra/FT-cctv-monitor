# NETRA server image. The edition is chosen at run time (docker-compose.yml):
#
#   speed  -- speed enforcement only: live speed camera, DISKA batch and
#             upload. For a modest CPU server.
#   full   -- the whole dashboard incl. helmet violations. For a strong
#             server; build with TORCH_INDEX=.../cu130 for an NVIDIA GPU.
#
# Models are NOT baked in: models/ is mounted from the host (yolo11n.pt is
# public, helm-v1.pt is private and must never sit in an image layer).
FROM python:3.12-slim

ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu

# libgl/libglib: OpenCV runtime. ffmpeg: RTSP and video decoding.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app

# torch first, from the index that matches the hardware; then the pinned
# rest. Both layers are cached until pyproject.toml changes.
RUN pip install torch==2.14.0 torchvision==0.29.0 --index-url ${TORCH_INDEX}
COPY pyproject.toml ./
RUN pip install -e .

COPY . .
RUN useradd --create-home --uid 1000 netra \
 && mkdir -p /data /app/outputs/calibration_frames \
 && chown -R netra:netra /data /app/outputs
USER netra

# Everything that must survive a rebuild lives in /data (a volume).
ENV NETRA_EDITION=full \
    SMART_CCTV_DB_PATH=/data/smart_cctv.db \
    SNAPSHOT_STORAGE_DIR=/data/snapshots \
    HELMET_EVIDENCE_DIR=/data/helmet_evidence \
    SMART_CCTV_BACKUP_DIR=/data/db-backups \
    DISKA_RESULTS_BACKUP_DIR=/data/diska_results
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"

# Migrate on every start (idempotent), then serve.
CMD ["sh", "-c", "cd backend && python -m alembic upgrade head && cd .. && exec uvicorn backend.app.main:app --host 0.0.0.0 --port 8000"]
