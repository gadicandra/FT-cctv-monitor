# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""The project's own ByteTrack settings and how VehicleTracker passes them on."""
import unittest
from unittest import mock

import numpy as np
import yaml

from vision.config import NMS_IOU_THRESHOLD
from vision.tracking.tracker import BYTETRACK_CONFIG, VehicleTracker


class TestTrackerConfigFile(unittest.TestCase):
    def test_file_exists_and_has_the_keys_ultralytics_reads(self):
        with open(BYTETRACK_CONFIG) as f:
            cfg = yaml.safe_load(f)
        self.assertEqual(cfg["tracker_type"], "bytetrack")
        for key in ("track_high_thresh", "track_low_thresh", "new_track_thresh",
                    "track_buffer", "match_thresh", "fuse_score"):
            self.assertIn(key, cfg)

    def test_matching_is_more_tolerant_than_the_ultralytics_default(self):
        with open(BYTETRACK_CONFIG) as f:
            self.assertGreater(yaml.safe_load(f)["match_thresh"], 0.8)

    def test_nms_threshold_is_below_the_ultralytics_default(self):
        self.assertLess(NMS_IOU_THRESHOLD, 0.7)


class TestVehicleTrackerWiring(unittest.TestCase):
    def _track_kwargs(self, **init_kwargs):
        with mock.patch("vision.tracking.tracker.load_yolo") as yolo:
            result = mock.Mock()
            result.boxes.id = None
            yolo.return_value.track.return_value = [result]
            VehicleTracker("m.pt", 640, **init_kwargs).track(np.zeros((8, 8, 3), dtype=np.uint8))
            return yolo.return_value.track.call_args.kwargs

    def test_defaults_use_the_repo_tracker_config_and_nms_iou(self):
        kwargs = self._track_kwargs()
        self.assertEqual(kwargs["tracker"], str(BYTETRACK_CONFIG))
        self.assertEqual(kwargs["iou"], NMS_IOU_THRESHOLD)

    def test_both_can_be_overridden(self):
        kwargs = self._track_kwargs(tracker_config="other.yaml", detector_options={"iou": 0.3})
        self.assertEqual(kwargs["tracker"], "other.yaml")
        self.assertEqual(kwargs["iou"], 0.3)


if __name__ == "__main__":
    unittest.main()
