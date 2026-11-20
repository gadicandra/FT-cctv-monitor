# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Scheduled retention cleanup (FR-17).

Deletes snapshot files and speed_records rows past their configured
retention period, and -- when DISKA is configured (PRD §6.10) -- DISKA result
folders older than DISKA_RESULT_RETENTION_DAYS (default 60) (backend/app/api/settings.py -- defaults 30 days for
snapshots, 365 for speed records, editable from the admin UI).

This process does not self-schedule -- run it periodically from an
external cron job, e.g.:

    0 3 * * * /path/to/.venv/bin/python /path/to/scripts/run_retention_cleanup.py
"""
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.db.database import SessionLocal
from backend.app.services import retention_service
from backend.app.services.diska_batch import DEFAULT_RESULT_RETENTION_DAYS, delete_expired_results
from backend.app.services.diska_client import DiskaClient, DiskaConfig, DiskaError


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

    # FR-35: DISKA result folders, only when DISKA is configured. Kept out of
    # retention_service so the local cleanup never depends on the network.
    try:
        client = DiskaClient(DiskaConfig.from_env())
    except DiskaError:
        return
    days = int(os.environ.get("DISKA_RESULT_RETENTION_DAYS", DEFAULT_RESULT_RETENTION_DAYS))
    try:
        deleted = delete_expired_results(client, days)
    except DiskaError as e:
        print(f"DISKA cleanup failed: {e}")
        sys.exit(1)
    print(f"Deleted {deleted} DISKA result folder(s) older than {days} days.")


if __name__ == "__main__":
    main()
