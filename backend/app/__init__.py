# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Load <repo>/.env once, before any module reads os.environ.

Every entry point -- uvicorn, scripts/*.py, cron -- imports backend.app first,
so this one place covers them all. Variables already set in the real
environment win over the file (override=False), so a systemd Environment= or
a one-off `VAR=x python ...` still takes precedence. The file is gitignored
(.env*) and must stay out of the repository: it holds the RTSP tokens.
See env.example for the names.
"""
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
