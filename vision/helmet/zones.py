# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Portal lane polygons for the helmet pipeline (FR-27).

These are not a homography calibration: each lane is a polygon on the road
surface, drawn once on a reference frame and copied into
configs/helmet/zones_<PORTAL>.json. A motorcycle belongs to a lane when its
ground-contact point (bottom-centre of the box, same idea as the speed
pipeline's FR-11) falls inside that polygon.
"""
import json
from dataclasses import dataclass
from pathlib import Path

ZONES_DIR = Path(__file__).resolve().parents[2] / "configs" / "helmet"
PORTALS = ("MSK", "KEL")

class ZoneFrameSizeError(Exception):
    """The video's frame size does not match the size the polygons were drawn on."""

@dataclass
class PortalZones:
    portal: str
    frame_width: int
    frame_height: int
    lanes: dict[str, list[tuple[float, float]]]  # lane id -> polygon points

def load_portal_zones(portal: str, zones_dir: Path = ZONES_DIR) -> PortalZones:
    if portal not in PORTALS:
        raise ValueError(f"Unknown portal {portal!r}; expected one of {PORTALS}")
    config = json.loads((zones_dir / f"zones_{portal}.json").read_text())
    return PortalZones(
        portal=portal,
        frame_width=config["frame_w"],
        frame_height=config["frame_h"],
        lanes={z["gate_id"]: [tuple(p) for p in z["points"]] for z in config["zones"]},
    )

def check_frame_size(zones: PortalZones, width: int, height: int) -> None:
    """Raise if the source frame is not the size the polygons were drawn on.

    Scaling the polygons would be wrong, not just imprecise: a different size
    usually means a different stream (Protect's Medium/Low) or zoom, which
    also moves the framing -- lanes would be assigned wrong with no error.
    """
    if (width, height) != (zones.frame_width, zones.frame_height):
        raise ZoneFrameSizeError(
            f"Portal {zones.portal} zones were drawn on {zones.frame_width}x{zones.frame_height} "
            f"frames, this source is {width}x{height}. Use the camera's High (main) RTSP "
            f"stream, or redraw the lane polygons for this frame size."
        )

def point_in_polygon(point: tuple[float, float], polygon: list[tuple[float, float]]) -> bool:
    """Ray casting. Points exactly on an edge may go either way, which is fine
    for a lane membership test."""
    x, y = point
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside

def lane_of(box: tuple[float, float, float, float], zones: PortalZones) -> str | None:
    """Lane whose polygon contains the box's ground-contact point, or None."""
    x1, _, x2, y2 = box
    contact = ((x1 + x2) / 2, y2)
    for lane_id, polygon in zones.lanes.items():
        if point_in_polygon(contact, polygon):
            return lane_id
    return None
