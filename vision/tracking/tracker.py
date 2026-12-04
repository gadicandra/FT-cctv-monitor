# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""ByteTrack-based vehicle tracker: assigns persistent IDs to detections across
frames (FR-10) and computes each vehicle's ground-contact reference point (FR-11)."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from vision.config import CLASS_CONFIDENCE_THRESHOLDS, NMS_IOU_THRESHOLD, VEHICLE_CLASS_IDS, YOLO_RAW_CONFIDENCE

# FR-10 calls for ByteTrack specifically, not BoT-SORT, which adds an
# appearance re-ID model we don't need at this milestone. The settings live
# in the repo (not Ultralytics' bundled default) because the default
# matching threshold fragments tracks -- see the comments in that file.
BYTETRACK_CONFIG = Path(__file__).resolve().parents[2] / "configs" / "tracker" / "bytetrack.yaml"



def load_yolo(model_path):
    """Import ultralytics only when a model is actually loaded, so the
    dashboard (records, calibration, DISKA upload) also runs on a computer
    that cannot run the models and has no torch/ultralytics installed."""
    try:
        from ultralytics import YOLO
    except ImportError as e:
        raise RuntimeError(
            "AI model libraries are not installed on this computer. "
            "Install the full stack with `pip install -e .` to run cameras."
        ) from e
    return YOLO(str(model_path))

@dataclass
class TrackedVehicle:
    track_id: int
    class_id: int
    class_name: str
    confidence: float
    box: tuple[int, int, int, int]  # x1, y1, x2, y2, in the original frame's pixel coordinates
    ground_contact_point: tuple[int, int]  # x, y


def ground_contact_point(box: tuple[int, int, int, int]) -> tuple[int, int]:
    """Return the bottom-centre of a bounding box as the vehicle's reference point.

    FR-11: we use bottom-centre, not the box centroid, because the bottom
    edge approximates the tyre contact patch -- the only part of the vehicle
    that actually sits on the calibrated ground plane. The centroid sits at a
    height above the ground that varies by vehicle class (a bus's centroid is
    much higher off the road than a motorcycle's), which would introduce a
    systematic, class-dependent error once this point is projected through
    the M0.4 homography into real-world coordinates.
    """
    x1, y1, x2, y2 = box
    return ((x1 + x2) // 2, y2)


def track_displacement(ground_contact_points: list[tuple[int, int]]) -> float:
    """Straight-line distance in pixels between a track's first and last
    ground-contact point, over its whole tracked lifetime.

    Used to tell real moving traffic apart from a parked vehicle or a
    flicker/ghost track (both stay near one spot): see
    vision.config.MIN_TRACK_DISPLACEMENT_PX.
    """
    if len(ground_contact_points) < 2:
        return 0.0
    (x1, y1), (x2, y2) = ground_contact_points[0], ground_contact_points[-1]
    return ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5


class VehicleTracker:
    def __init__(
        self,
        model_path: str | Path,
        inference_size: int,
        tracker_config: str | Path = BYTETRACK_CONFIG,
        detector_options: dict | None = None,
    ) -> None:
        self.model = load_yolo(model_path)
        self.inference_size = inference_size
        self.tracker_config = str(tracker_config)
        # Extra keyword args for model.track(), on top of the NMS IoU default.
        self.detector_options = {"iou": NMS_IOU_THRESHOLD, **(detector_options or {})}

    def track(self, frame: np.ndarray) -> list[TrackedVehicle]:
        """Run detection + ByteTrack on one frame, then apply vision/config.py's
        per-class confidence thresholds -- tracking must not bypass that filter.

        Call once per frame, in frame order, on frames from a single video.
        persist=True keeps ByteTrack's internal track state (Kalman filters,
        ID counter) alive between calls; without it every call would be
        treated as the first frame of a brand-new video and every detection
        would get a new ID.
        """
        results = self.model.track(
            frame,
            imgsz=self.inference_size,
            conf=YOLO_RAW_CONFIDENCE,
            classes=list(VEHICLE_CLASS_IDS.keys()),
            tracker=self.tracker_config,
            persist=True,
            verbose=False,
            **self.detector_options,
        )[0]

        boxes = results.boxes
        if boxes.id is None:
            # No detection in this frame has been confirmed into a track yet
            # (e.g. the very first frame(s), before ByteTrack has enough
            # history to assign an ID).
            return []

        tracked_vehicles = []
        for box in boxes:
            class_id = int(box.cls[0])
            confidence = float(box.conf[0])
            if confidence < CLASS_CONFIDENCE_THRESHOLDS[class_id]:
                continue
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            bbox = (int(x1), int(y1), int(x2), int(y2))
            tracked_vehicles.append(
                TrackedVehicle(
                    track_id=int(box.id[0]),
                    class_id=class_id,
                    class_name=VEHICLE_CLASS_IDS[class_id],
                    confidence=confidence,
                    box=bbox,
                    ground_contact_point=ground_contact_point(bbox),
                )
            )
        return tracked_vehicles
