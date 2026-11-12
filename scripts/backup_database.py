# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Scheduled database backup.

Takes a consistent snapshot of the SQLite database via sqlite3's own
`.backup()` API -- not a plain file copy, which could miss data still
sitting in the WAL file (backend/app/db/database.py runs in WAL mode)
instead of the main database file. Deletes backups older than the
retention window.

This process does not self-schedule -- run it periodically from an
external cron job, e.g.:

    0 2 * * * /path/to/.venv/bin/python /path/to/scripts/backup_database.py
"""
import datetime
import os
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.db.database import DB_PATH  # noqa: E402

# Configurable via env var so a real deployment can point backups
# somewhere durable (a different disk/mount) -- same pattern as
# SNAPSHOT_STORAGE_DIR and SMART_CCTV_DB_PATH. Defaults to a directory
# under the user's home, not inside the repo.
BACKUP_DIR = Path(os.environ.get(
    "SMART_CCTV_BACKUP_DIR",
    str(Path.home() / ".smart-cctv-monitor" / "db-backups"),
))

# How many days of backups to keep. Not read from an env var -- this is
# an operational choice made once per deployment, not something that
# should change silently between runs.
RETENTION_DAYS = 30


def take_backup() -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest_path = BACKUP_DIR / f"smart_cctv-{timestamp}.db"

    source = sqlite3.connect(DB_PATH)
    dest = sqlite3.connect(dest_path)
    try:
        source.backup(dest)
    finally:
        dest.close()
        source.close()

    return dest_path


def prune_old_backups() -> list[Path]:
    cutoff = datetime.datetime.now() - datetime.timedelta(days=RETENTION_DAYS)
    deleted = []
    for backup_file in BACKUP_DIR.glob("smart_cctv-*.db"):
        if datetime.datetime.fromtimestamp(backup_file.stat().st_mtime) < cutoff:
            backup_file.unlink()
            deleted.append(backup_file)
    return deleted


def main() -> None:
    dest_path = take_backup()
    size_mb = dest_path.stat().st_size / (1024 * 1024)
    print(f"Backed up {DB_PATH} -> {dest_path} ({size_mb:.2f} MB)")

    deleted = prune_old_backups()
    if deleted:
        print(f"Removed {len(deleted)} backup(s) older than {RETENTION_DAYS} days.")


if __name__ == "__main__":
    main()
