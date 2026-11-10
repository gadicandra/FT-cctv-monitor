# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""FR-28 acceptance, without the model or a GPU: HelmetDetector runs on
scripted detections so voting, lanes and passenger handling are tested apart
from model quality."""
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from vision.config import (
    HELMET_CLASS_HELMET,
    HELMET_CLASS_MOTORCYCLE,
    HELMET_CLASS_NO_HELMET,
    HELMET_CLASS_RIDER,
    HELMET_LOST_AFTER_FRAMES,
    HELMET_MIN_FRAMES,
)
from vision.helmet.detector import HelmetDetector
from vision.helmet.zones import ZoneFrameSizeError, check_frame_size, lane_of, load_portal_zones

ZONES = load_portal_zones("MSK")
POLY = np.array(ZONES.lanes["MSK-G2"], float)
CX, CY = POLY[:, 0].mean(), POLY[:, 1].mean()
FRAME = np.zeros((ZONES.frame_height, ZONES.frame_width, 3), np.uint8)

class _T:
    def __init__(self, a): self.a = np.asarray(a, float)
    def cpu(self): return self
    def numpy(self): return self.a
    def int(self): return _T(self.a.astype(int))

class FakeModel:
    """Returns the same detections (box, cls, conf, track_id) every frame."""
    def __init__(self): self.dets = []
    def track(self, frame, **kwargs):
        d = self.dets
        boxes = SimpleNamespace(
            xyxy=_T([b for b, *_ in d]), cls=_T([c for _, c, *_ in d]),
            conf=_T([f for *_, f, _ in d]), id=_T([t for *_, t in d]) if d else None,
        )
        boxes.__len__ = None
        return [SimpleNamespace(boxes=_Boxes(boxes, len(d)))]

class _Boxes:
    def __init__(self, ns, n): self.__dict__.update(ns.__dict__); self._n = n
    def __len__(self): return self._n

def two_up(passenger_cls=HELMET_CLASS_NO_HELMET, driver_cls=HELMET_CLASS_HELMET, dy=0):
    """A motorcycle in the middle of lane MSK-G2: driver + passenger."""
    y = CY + dy
    return [
        ([CX - 150, y - 300, CX + 150, y], HELMET_CLASS_MOTORCYCLE, 0.9, 1),
        ([CX - 140, y - 620, CX + 60, y - 150], HELMET_CLASS_RIDER, 0.9, 2),
        ([CX - 40, y - 580, CX + 150, y - 120], HELMET_CLASS_RIDER, 0.9, 3),
        ([CX - 90, y - 615, CX - 10, y - 530], driver_cls, 0.9, 4),
        ([CX + 20, y - 575, CX + 95, y - 495], passenger_cls, 0.8, 5),
    ]

def make_detector() -> HelmetDetector:
    with mock.patch("vision.helmet.detector.YOLO", return_value=FakeModel()):
        return HelmetDetector("unused.pt", ZONES)

def run(detector, scene, frames, start=0):
    detector.model.dets = scene
    out = []
    for i in range(start, start + frames):
        v, _ = detector.process(FRAME, i)
        out += v
    return out

def leave(detector, start):
    return run(detector, [], HELMET_LOST_AFTER_FRAMES + 2, start)

class TestHelmetDetector(unittest.TestCase):
    def test_helmetless_passenger_behind_compliant_driver_is_one_violation(self) -> None:
        d = make_detector()
        v = run(d, two_up(), 12) + leave(d, 12)
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0].lane, "MSK-G2")
        self.assertEqual(v[0].role, "passenger")
        self.assertEqual(v[0].n_frames, 12)
        self.assertIsNotNone(v[0].frame)

    def test_compliant_riders_produce_nothing(self) -> None:
        d = make_detector()
        self.assertEqual(run(d, two_up(passenger_cls=HELMET_CLASS_HELMET), 12) + leave(d, 12), [])

    def test_short_track_is_not_enough_evidence(self) -> None:
        d = make_detector()
        self.assertEqual(run(d, two_up(), HELMET_MIN_FRAMES - 1) + leave(d, HELMET_MIN_FRAMES), [])

    def test_track_that_drops_out_and_returns_is_still_one_violation(self) -> None:
        d = make_detector()
        v = run(d, two_up(), 10) + leave(d, 10)
        v += run(d, two_up(), 10, 40) + leave(d, 50)
        self.assertEqual(len(v), 1)

    def test_motorcycle_outside_every_lane_is_ignored(self) -> None:
        d = make_detector()
        self.assertEqual(run(d, two_up(dy=-1500), 12) + leave(d, 12), [])

    def test_pedestrian_without_helmet_is_ignored(self) -> None:
        """A bare head with no rider/motorcycle around it never associates."""
        d = make_detector()
        scene = [([CX - 40, CY - 200, CX + 40, CY - 120], HELMET_CLASS_NO_HELMET, 0.95, 9)]
        self.assertEqual(run(d, scene, 12) + leave(d, 12), [])

    def test_flush_judges_open_tracks_at_end_of_source(self) -> None:
        d = make_detector()
        run(d, two_up(), 12)
        self.assertEqual(len(d.flush()), 1)

class TestZones(unittest.TestCase):
    def test_lane_of_uses_ground_contact_point(self) -> None:
        self.assertEqual(lane_of((CX - 50, CY - 400, CX + 50, CY), ZONES), "MSK-G2")
        self.assertIsNone(lane_of((CX - 50, CY - 2000, CX + 50, CY - 1600), ZONES))

    def test_wrong_frame_size_is_rejected_not_scaled(self) -> None:
        check_frame_size(ZONES, 3840, 2160)
        with self.assertRaises(ZoneFrameSizeError):
            check_frame_size(ZONES, 1280, 720)

if __name__ == "__main__":
    unittest.main()
