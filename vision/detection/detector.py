# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""YOLO vehicle detector, filtered to the enabled vehicle classes only (FR-09,
vision/config.py)."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from vision.config import CLASS_CONFIDENCE_THRESHOLDS, VEHICLE_CLASS_IDS, YOLO_RAW_CONFIDENCE
from vision.tracking.tracker import load_yolo


@dataclass
class Detection:
    class_id: int
    class_name: str
    confidence: float
    box: tuple[int, int, int, int]  # x1, y1, x2, y2, in the original frame's pixel coordinates


class VehicleDetector:
    def __init__(self, model_path: str | Path, inference_size: int) -> None:
        self.model = load_yolo(model_path)
        self.inference_size = inference_size

    def detect(self, frame: np.ndarray) -> list[Detection]:
        """Run detection on one frame, then apply vision/config.py's per-class
        confidence thresholds. Discards every class except the enabled vehicle classes."""
        # `classes=` restricts YOLO's own output/NMS to these class IDs, so
        # non-vehicle detections never exist in `results` at all -- nothing
        # to filter out afterwards.
        #
        # `conf=YOLO_RAW_CONFIDENCE` is deliberately below every value in
        # CLASS_CONFIDENCE_THRESHOLDS -- otherwise YOLO would discard a
        # detection before the per-class filter below ever saw it.
        #
        # `results.boxes.xyxy` comes back in the ORIGINAL frame's coordinate
        # space even though inference itself ran at `self.inference_size`:
        # Ultralytics rescales internally before returning results, so the
        # caller never has to think about the inference resolution.
        results = self.model.predict(
            frame,
            imgsz=self.inference_size,
            conf=YOLO_RAW_CONFIDENCE,
            classes=list(VEHICLE_CLASS_IDS.keys()),
            verbose=False,
        )[0]

        detections = []
        for box in results.boxes:
            class_id = int(box.cls[0])
            confidence = float(box.conf[0])
            if confidence < CLASS_CONFIDENCE_THRESHOLDS[class_id]:
                continue
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            detections.append(
                Detection(
                    class_id=class_id,
                    class_name=VEHICLE_CLASS_IDS[class_id],
                    confidence=confidence,
                    box=(int(x1), int(y1), int(x2), int(y2)),
                )
            )
        return detections
