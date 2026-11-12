# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Scheduled retention cleanup (FR-17).

Deletes snapshot files and speed_records rows past their configured
retention period (backend/app/api/settings.py -- defaults 30 days for
snapshots, 365 for speed records, editable from the admin UI).

This process does not self-schedule -- run it periodically from an
external cron job, e.g.:

    0 3 * * * /path/to/.venv/bin/python /path/to/scripts/run_retention_cleanup.py
"""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.db.database import SessionLocal
from backend.app.services import retention_service


def main() -> None:
    db = SessionLocal()
    try:
        result = retention_service.run_cleanup(db)
        print(
            f"Deleted {result['deleted_snapshot_files']} snapshot file(s), "
            f"{result['deleted_speed_records']} speed record(s), "
            f"{result['deleted_helmet_evidence_files']} helmet evidence file(s) and "
            f"{result['deleted_helmet_violations']} helmet violation(s) past retention."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
