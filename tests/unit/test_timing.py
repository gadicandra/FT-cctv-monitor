# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for FR-13: file-source timing must come from frame_index / fps,
not wall-clock time.

SpeedEstimator (vision/speed/line_crossing.py) only ever uses frame-based
timing. These tests prove why that matters: they compute the same 45-frame,
30fps zone traversal two ways and show wall-clock timing gives a materially
different, wrong answer whenever processing speed departs from real-time
playback speed -- which it always does for a file source.
"""
import unittest

from vision.speed.line_crossing import SpeedEstimator

ENTRY_LINE = ((0, 100), (200, 100))
EXIT_LINE = ((0, 300), (200, 300))
ZONE_DISTANCE_M = 22
VIDEO_FPS = 30
ELAPSED_FRAMES = 45


class TestFrameBasedTimingIsCorrect(unittest.TestCase):
    def test_speed_estimator_uses_frame_index_over_fps(self) -> None:
        est = SpeedEstimator(ENTRY_LINE, EXIT_LINE, ZONE_DISTANCE_M, VIDEO_FPS)
        est.update(1, (100, 90), 99)
        est.update(1, (100, 110), 100)
        est.update(1, (100, 290), 144)
        record = est.update(1, (100, 310), 145)

        self.assertAlmostEqual(record.elapsed_seconds, ELAPSED_FRAMES / VIDEO_FPS)
        self.assertAlmostEqual(record.speed_kmh, 52.8, places=1)


class TestWallClockTimingWouldBeWrong(unittest.TestCase):
    def test_wallclock_timing_produces_a_different_wrong_speed(self) -> None:
        """The correct elapsed time for this traversal is fixed by the video
        itself: 45 frames at 30fps is 1.5 seconds, however long it took to
        process. A pipeline that measured elapsed time with time.time()
        instead would report however long processing actually took --
        which depends on the machine and load, not the video -- and for a
        file source that is essentially never equal to 1.5s.
        """
        correct_elapsed_seconds = ELAPSED_FRAMES / VIDEO_FPS
        correct_speed_kmh = (ZONE_DISTANCE_M / correct_elapsed_seconds) * 3.6
        self.assertAlmostEqual(correct_speed_kmh, 52.8, places=1)

        # The file is processed at 2x real-time (a plausible, unremarkable
        # rate for an offline pipeline) -- wall-clock elapsed time is half
        # the true video time.
        processing_speed_multiplier = 2.0
        wrong_wallclock_elapsed_seconds = correct_elapsed_seconds / processing_speed_multiplier
        wrong_speed_kmh = (ZONE_DISTANCE_M / wrong_wallclock_elapsed_seconds) * 3.6

        self.assertNotAlmostEqual(wrong_speed_kmh, correct_speed_kmh, places=1)
        self.assertAlmostEqual(wrong_speed_kmh, correct_speed_kmh * processing_speed_multiplier, places=1)


if __name__ == "__main__":
    unittest.main()
