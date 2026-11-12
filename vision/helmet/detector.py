# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Helmet violation detection: frame in, finished violations out (FR-28).

Per processed frame:

    model.track(persist=True)   4 classes, track IDs on rider/motorcycle
      -> lanes                  motorcycles inside a portal lane polygon
                                (ground-contact point; riders are NOT tested
                                against the zone, see below)
      -> associate()            head -> rider -> motorcycle, passengers too
      -> accumulate             per (motorcycle, rider) track
      -> judge when lost        majority vote over the whole track

Only violations leave this module. A compliant rider is never reported.

Three decisions that each fixed a real bug found on SHE's validation clips:

1. Riders are not filtered by the lane polygon, only motorcycles are. A
   rider box's bottom edge is the seat/legs, not the road, and on a
   two-up motorcycle the driver's box ends higher than the passenger's --
   filtering riders dropped the driver and relabelled the passenger as the
   driver.
2. A track is keyed by (motorcycle id, rider id), never by role. Role is
   recomputed per frame from which heads happened to be detected; keying on
   it mixed the compliant driver's votes into the passenger's track, and the
   passenger lost the vote.
3. One track yields at most one violation, even if it briefly disappears and
   comes back under the same IDs. Without this, one person produced two
   records six seconds apart.

Pure CV: no web framework, no database (FR-23).
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

from vision.config import (
    HELMET_CLASS_MOTORCYCLE,
    HELMET_CLASS_NO_HELMET,
    HELMET_CLASS_RIDER,
    HELMET_EVENT_CONF,
    HELMET_INFERENCE_SIZE,
    HELMET_LOST_AFTER_FRAMES,
    HELMET_MIN_FRAMES,
    HELMET_MIN_LANE_RATIO,
    HELMET_MIN_VOTE_RATIO,
    HELMET_TRACK_CONF,
)
from vision.helmet.associate import associate
from vision.helmet.zones import PortalZones, lane_of
from vision.tracking.tracker import BYTETRACK_CONFIG

@dataclass
class HelmetObservation:
    """One rider in one processed frame. The frame itself is kept only for the
    observation that ends up as evidence."""
    frame_index: int
    lane: str
    role: str
    cls: int
    confidence: float
    head_box: tuple[float, float, float, float]
    moto_box: tuple[float, float, float, float]
    n_heads: int
    sharpness: float

@dataclass
class HelmetViolation:
    track_key: tuple[int, int]      # (motorcycle track id, rider track id) -- unique within a run only
    lane: str
    role: str                       # "rider" | "passenger" -- a reviewer hint, never a basis for sanction
    frame_index: int                # frame of the evidence observation
    confidence: float
    vote_ratio: float
    n_frames: int
    head_box: tuple[float, float, float, float]
    moto_box: tuple[float, float, float, float]
    frame: np.ndarray               # the evidence frame, unannotated

def _sharpness(frame: np.ndarray, box) -> float:
    x1, y1, x2, y2 = (int(v) for v in box)
    crop = frame[max(0, y1):y2, max(0, x1):x2]
    if crop.size == 0:
        return 0.0
    return float(cv2.Laplacian(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())

def _evidence_score(obs: HelmetObservation) -> float:
    """Which no_helmet observation to keep as evidence. A reviewer has to SEE
    the missing helmet, so sharpness weighs most; a bigger motorcycle box
    means closer to the camera."""
    x1, y1, x2, y2 = obs.moto_box
    area = (x2 - x1) * (y2 - y1)
    return 0.4 * min(obs.sharpness / 500.0, 1.0) + 0.3 * min(area / 200_000.0, 1.0) + 0.3 * obs.confidence

class HelmetDetector:
    """Stateful per stream: one instance per camera run. model.track(persist=True)
    keeps tracker state inside the model object, so sharing an instance across
    two cameras would mix their track IDs."""

    def __init__(self, model_path: str | Path, zones: PortalZones, inference_size: int = HELMET_INFERENCE_SIZE) -> None:
        self.model = YOLO(str(model_path))
        self.zones = zones
        self.inference_size = inference_size
        self._tracks: dict[tuple[int, int], list[HelmetObservation]] = defaultdict(list)
        self._last_seen: dict[tuple[int, int], int] = {}
        self._reported: set[tuple[int, int]] = set()
        # Best no_helmet evidence seen so far per track: (score, observation,
        # frame). Only one 4K frame per track is ever held -- keeping every
        # no_helmet frame would be ~25 MB each for a rider stuck at the gate.
        self._best: dict[tuple[int, int], tuple[float, HelmetObservation, np.ndarray]] = {}

    def process(self, frame: np.ndarray, frame_index: int) -> tuple[list[HelmetViolation], list]:
        """Returns (violations finished on this frame, this frame's associations
        for drawing). Call in frame order, one stream per instance."""
        result = self.model.track(
            frame, imgsz=self.inference_size, conf=HELMET_TRACK_CONF, tracker=str(BYTETRACK_CONFIG),
            persist=True, verbose=False,
        )[0]
        boxes = result.boxes
        associations = []
        if boxes is not None and boxes.id is not None and len(boxes) > 0:
            xyxy = boxes.xyxy.cpu().numpy()
            cls = boxes.cls.int().cpu().numpy()
            conf = boxes.conf.cpu().numpy()
            tid = boxes.id.int().cpu().numpy()

            heads = [(xyxy[i], int(cls[i]), float(conf[i])) for i in range(len(cls))
                     if cls[i] not in (HELMET_CLASS_RIDER, HELMET_CLASS_MOTORCYCLE)]
            riders = [(xyxy[i], int(tid[i])) for i in range(len(cls)) if cls[i] == HELMET_CLASS_RIDER]
            motos_by_lane: dict[str, list] = defaultdict(list)
            for i in range(len(cls)):
                if cls[i] == HELMET_CLASS_MOTORCYCLE:
                    lane = lane_of(tuple(xyxy[i]), self.zones)
                    if lane is not None:
                        motos_by_lane[lane].append((xyxy[i], int(tid[i])))

            for lane, motos in motos_by_lane.items():
                for a in associate(heads, riders, motos):
                    rider_tid = next(t for box, t in riders if box is a["rider_box"])
                    key = (a["moto_tid"], rider_tid)
                    head = tuple(float(v) for v in a["head_box"])
                    obs = HelmetObservation(
                        frame_index=frame_index, lane=lane, role=a["role"], cls=a["cls"],
                        confidence=a["conf"], head_box=head,
                        moto_box=tuple(float(v) for v in a["moto_box"]), n_heads=a["n_heads"],
                        sharpness=_sharpness(frame, head),
                    )
                    self._tracks[key].append(obs)
                    if obs.cls == HELMET_CLASS_NO_HELMET:
                        score = _evidence_score(obs)
                        if key not in self._best or score > self._best[key][0]:
                            self._best[key] = (score, obs, frame)
                    self._last_seen[key] = frame_index
                    associations.append((lane, a))

        lost = [k for k, f in self._last_seen.items() if frame_index - f > HELMET_LOST_AFTER_FRAMES]
        violations = [v for k in lost if (v := self._judge(k)) is not None]
        return violations, associations

    def flush(self) -> list[HelmetViolation]:
        """Judge every open track -- call once when the source ends."""
        return [v for k in list(self._tracks) if (v := self._judge(k)) is not None]

    def _judge(self, key: tuple[int, int]) -> HelmetViolation | None:
        observations = self._tracks.pop(key, [])
        self._last_seen.pop(key, None)
        best_entry = self._best.pop(key, None)
        if key in self._reported or len(observations) < HELMET_MIN_FRAMES:
            return None

        verdict, votes = Counter(o.cls for o in observations).most_common(1)[0]
        vote_ratio = votes / len(observations)
        if verdict != HELMET_CLASS_NO_HELMET or vote_ratio < HELMET_MIN_VOTE_RATIO:
            return None
        no_helmet = [o for o in observations if o.cls == HELMET_CLASS_NO_HELMET]
        if max(o.confidence for o in no_helmet) < HELMET_EVENT_CONF:
            return None
        lane, lane_votes = Counter(o.lane for o in observations).most_common(1)[0]
        if lane_votes / len(observations) < HELMET_MIN_LANE_RATIO:
            return None

        self._reported.add(key)
        # Role per frame depends on which heads happened to be detected; one
        # frame showing 2+ heads on this motorcycle is enough to call it two-up.
        two_up = [o for o in observations if o.n_heads > 1]
        role = Counter(o.role for o in two_up).most_common(1)[0][0] if two_up else "rider"
        _, best, frame = best_entry
        return HelmetViolation(
            track_key=key, lane=lane, role=role, frame_index=best.frame_index,
            confidence=best.confidence, vote_ratio=vote_ratio, n_frames=len(observations),
            head_box=best.head_box, moto_box=best.moto_box, frame=frame,
        )
