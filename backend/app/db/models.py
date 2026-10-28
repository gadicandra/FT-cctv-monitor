# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, JSON, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from .database import Base

class User(Base):
    """Admin account (FR-25). Created only via scripts/create_admin.py --
    there is no signup endpoint, and no default account ships in the repo."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    sessions = relationship("UserSession", back_populates="user")


class UserSession(Base):
    """A logged-in session (FR-25: "sessions expire"). The token is the
    opaque value stored in the session cookie; expires_at is checked on
    every request, not just at login time."""
    __tablename__ = "user_sessions"

    token = Column(String, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)

    user = relationship("User", back_populates="sessions")


class RetentionSettings(Base):
    """Single-row settings table (FR-17). Always id=1 -- see
    retention_service.get_or_create_settings(). Configurable from the admin
    UI, not buried in a config file, per FR-17's acceptance."""
    __tablename__ = "retention_settings"

    id = Column(Integer, primary_key=True)
    snapshot_retention_days = Column(Integer, nullable=False)
    speed_record_retention_days = Column(Integer, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)


class Camera(Base):
    __tablename__ = "cameras"

    id = Column(Integer, primary_key=True, index=True)
    # Not unique=True: FR-03 requires uniqueness only among non-deleted
    # cameras, which backend/app/api/cameras.py enforces at the application
    # layer -- a plain DB-level unique index would block reusing a
    # soft-deleted camera's name.
    name = Column(String, index=True, nullable=False)
    location = Column(String)
    source_type = Column(String, nullable=False)
    source_url = Column(String)
    credential_ref = Column(String)
    speed_limit_kmh = Column(Integer)
    direction_a_label = Column(String)
    direction_b_label = Column(String)
    status = Column(String, default="unconfigured")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    calibrations = relationship("Calibration", back_populates="camera")
    sessions = relationship("ProcessingSession", back_populates="camera")
    speed_records = relationship("SpeedRecord", back_populates="camera")


class Calibration(Base):
    __tablename__ = "calibrations"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id"), nullable=False)
    version = Column(Integer, nullable=False)
    frame_width = Column(Integer)
    frame_height = Column(Integer)
    image_points = Column(JSON)
    world_width_m = Column(Float)
    world_height_m = Column(Float)
    homography_matrix = Column(JSON)
    entry_line = Column(JSON)
    exit_line = Column(JSON)
    zone_distance_m = Column(Float)
    reprojection_error_px = Column(Float)
    reference_frame_path = Column(String)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    created_by = Column(Integer)  # User ID, FK omitted for now since users table is M1.5

    camera = relationship("Camera", back_populates="calibrations")
    sessions = relationship("ProcessingSession", back_populates="calibration")
    speed_records = relationship("SpeedRecord", back_populates="calibration")


class ProcessingSession(Base):
    __tablename__ = "processing_sessions"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id"), nullable=False)
    calibration_id = Column(Integer, ForeignKey("calibrations.id"), nullable=False)
    started_at = Column(DateTime, default=datetime.datetime.utcnow)
    stopped_at = Column(DateTime, nullable=True)
    stop_reason = Column(String, nullable=True)
    frames_processed = Column(Integer, default=0)
    avg_fps = Column(Float, nullable=True)
    dropped_frames = Column(Integer, default=0)

    camera = relationship("Camera", back_populates="sessions")
    calibration = relationship("Calibration", back_populates="sessions")
    speed_records = relationship("SpeedRecord", back_populates="session")


class SpeedRecord(Base):
    __tablename__ = "speed_records"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id"), nullable=False)
    session_id = Column(Integer, ForeignKey("processing_sessions.id"), nullable=False)
    calibration_id = Column(Integer, ForeignKey("calibrations.id"), nullable=False)
    
    track_id = Column(Integer, nullable=False)
    vehicle_class = Column(String, nullable=False)
    detection_confidence = Column(Float)
    speed_kmh = Column(Float, nullable=False)
    direction = Column(String)
    entry_timestamp = Column(DateTime)
    exit_timestamp = Column(DateTime)
    elapsed_seconds = Column(Float)
    
    # Denormalized fields per PRD 12.1
    zone_distance_m = Column(Float)
    applied_speed_limit_kmh = Column(Integer)
    is_overspeed = Column(Boolean, default=False)
    quality_flag = Column(String, default="ok")
    snapshot_path = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    camera = relationship("Camera", back_populates="speed_records")
    session = relationship("ProcessingSession", back_populates="speed_records")
    calibration = relationship("Calibration", back_populates="speed_records")
