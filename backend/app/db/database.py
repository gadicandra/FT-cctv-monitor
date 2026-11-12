# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Configurable via env var so a real deployment can keep the database
# file outside the repo tree -- same reasoning as SNAPSHOT_STORAGE_DIR
# (backend/app/services/snapshot_service.py): a redeploy/reset of the
# project directory must never be able to take the database with it.
# Defaults to the historical in-repo location for local dev.
DB_PATH = os.environ.get("SMART_CCTV_DB_PATH", os.path.join(BASE_DIR, "smart_cctv.db"))
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)


# WAL mode: SQLite's default journal mode locks the whole database file
# for the duration of a write. CVWorker writes a speed record every time
# a vehicle completes the measurement zone while a camera is running,
# and the Admin UI polls status/records every few seconds in parallel --
# WAL lets those reads proceed without waiting on the writer.
@event.listens_for(engine, "connect")
def _enable_wal(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
