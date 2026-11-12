# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for line-crossing geometry and speed estimation (FR-12)."""
import unittest

from vision.speed.line_crossing import SpeedEstimator, crosses_line, crosses_line_carrying_forward

ENTRY_LINE = ((0, 100), (200, 100))
EXIT_LINE = ((0, 300), (200, 300))


class TestCrossesLine(unittest.TestCase):
    def test_north_to_south_crosses_horizontal_line(self) -> None:
        self.assertTrue(crosses_line((100, 50), (100, 150), (0, 100), (200, 100)))

    def test_moving_along_the_line_does_not_cross(self) -> None:
        self.assertFalse(crosses_line((150, 100), (50, 100), (0, 100), (200, 100)))

    def test_stopping_just_before_the_line_does_not_cross(self) -> None:
        self.assertFalse(crosses_line((100, 80), (100, 95), (0, 100), (200, 100)))


class TestCrossesLineCarryingForward(unittest.TestCase):
    """A point landing exactly on the line (side == 0) must not be silently
    treated as "no crossing" -- it must carry forward the last unambiguous
    side until a later point resolves clearly to one side or the other."""

    LINE = ((0, 100), (200, 100))

    def test_on_line_then_opposite_side_detects_crossing(self) -> None:
        # prev: north of the line (y=80). curr: exactly on the line. next: south (y=120).
        reference = (100, 80)
        crossed, reference = crosses_line_carrying_forward(reference, (100, 100), *self.LINE)
        self.assertFalse(crossed)
        self.assertEqual(reference, (100, 80))  # unresolved -- reference not advanced

        crossed, reference = crosses_line_carrying_forward(reference, (100, 120), *self.LINE)
        self.assertTrue(crossed)
        self.assertEqual(reference, (100, 120))

    def test_on_line_then_same_side_detects_no_crossing(self) -> None:
        # prev: north of the line (y=80). curr: exactly on the line. next: north again (y=90).
        reference = (100, 80)
        crossed, reference = crosses_line_carrying_forward(reference, (100, 100), *self.LINE)
        self.assertFalse(crossed)

        crossed, reference = crosses_line_carrying_forward(reference, (100, 90), *self.LINE)
        self.assertFalse(crossed)
        self.assertEqual(reference, (100, 90))

    def test_multiple_consecutive_on_line_points_handled_without_crashing(self) -> None:
        reference = (100, 80)
        for _ in range(3):
            crossed, reference = crosses_line_carrying_forward(reference, (100, 100), *self.LINE)
            self.assertFalse(crossed)
            self.assertEqual(reference, (100, 80))  # still unresolved after repeats

        # Finally resolves once a point clearly lands on the opposite side.
        crossed, reference = crosses_line_carrying_forward(reference, (100, 120), *self.LINE)
        self.assertTrue(crossed)
        self.assertEqual(reference, (100, 120))


class TestSpeedEstimator(unittest.TestCase):
    def test_completed_zone_traversal_computes_speed(self) -> None:
        est = SpeedEstimator(ENTRY_LINE, EXIT_LINE, zone_distance_m=22, video_fps=30)
        self.assertIsNone(est.update(1, (100, 90), 99))
        self.assertIsNone(est.update(1, (100, 110), 100))  # crosses entry
        self.assertIsNone(est.update(1, (100, 290), 144))  # inside the zone, no crossing
        record = est.update(1, (100, 310), 145)  # crosses exit

        self.assertIsNotNone(record)
        self.assertEqual(record.direction, "direction_a")
        self.assertEqual(record.entry_frame, 100)
        self.assertEqual(record.exit_frame, 145)
        self.assertEqual(record.elapsed_frames, 45)
        self.assertAlmostEqual(record.elapsed_seconds, 1.5)
        self.assertAlmostEqual(record.speed_kmh, 52.8, places=1)
        self.assertEqual(record.status, "plausible")

    def test_entry_crossed_but_never_exits_times_out_with_no_record(self) -> None:
        est = SpeedEstimator(ENTRY_LINE, EXIT_LINE, zone_distance_m=22, video_fps=30, timeout_frames=50)
        self.assertIsNone(est.update(2, (100, 90), 99))
        self.assertIsNone(est.update(2, (100, 110), 100))  # crosses entry, pending

        # Well past the timeout, still inside the zone (no exit crossing yet).
        # This call also proves the pending entry was actually discarded, not
        # just delayed: it resets the baseline instead of carrying frame 100
        # forward.
        self.assertIsNone(est.update(2, (100, 110), 200))

        # Now cross the exit line. If the original entry crossing had leaked
        # through, this would complete a (wrong) record.
        record = est.update(2, (100, 310), 201)
        self.assertIsNone(record)
        self.assertEqual(est.timed_out_tracks, [2])

    def test_reverse_direction_produces_direction_b_record(self) -> None:
        est = SpeedEstimator(ENTRY_LINE, EXIT_LINE, zone_distance_m=22, video_fps=30)
        self.assertIsNone(est.update(3, (100, 310), 199))
        self.assertIsNone(est.update(3, (100, 290), 200))  # crosses exit first
        self.assertIsNone(est.update(3, (100, 110), 240))  # inside the zone, no crossing
        record = est.update(3, (100, 90), 245)  # crosses entry second

        self.assertIsNotNone(record)
        self.assertEqual(record.direction, "direction_b")
        self.assertEqual(record.exit_frame, 200)
        self.assertEqual(record.entry_frame, 245)
        self.assertEqual(record.elapsed_frames, 45)
        self.assertAlmostEqual(record.speed_kmh, 52.8, places=1)

    def test_reversal_through_entry_line_restarts_the_pending_attempt(self) -> None:
        est = SpeedEstimator(ENTRY_LINE, EXIT_LINE, zone_distance_m=22, video_fps=30)
        self.assertIsNone(est.update(4, (100, 90), 50))
        self.assertIsNone(est.update(4, (100, 110), 51))  # crosses entry
        self.assertIsNone(est.update(4, (100, 90), 52))  # reverses back across entry: no record

        record = est.update(4, (100, 310), 53)  # now completes the zone normally
        self.assertIsNotNone(record)
        # The pending attempt restarted at the second entry crossing (frame
        # 52), not the aborted first one (frame 51).
        self.assertEqual(record.entry_frame, 52)

    def test_timeout_log_distinguishes_lost_id_from_still_tracked_id(self) -> None:
        """The timeout warning's "last actually detected" gap must tell apart
        a track whose ID the tracker stopped reporting early (gap stays
        large, close to the full pending duration) from one that kept being
        detected every single frame but simply never reached the other line
        (gap stays near zero, however long it was pending)."""
        est = SpeedEstimator(ENTRY_LINE, EXIT_LINE, zone_distance_m=22, video_fps=30, timeout_frames=50)

        # Track 10 crosses entry at frame 100, then is never updated again --
        # as if the tracker lost/switched this ID right after. Confidence at
        # that last sighting is stamped into the eventual timeout warning.
        est.update(10, (100, 90), 99)
        est.update(10, (100, 110), 100, confidence=0.13)

        # Track 11 also crosses entry at frame 100, but keeps getting
        # updated on every single frame up to the timeout -- its ID is
        # never lost, it just never crosses the exit line.
        est.update(11, (100, 90), 99)
        est.update(11, (100, 110), 100)
        for frame in range(101, 151):
            est.update(11, (100, 110), frame)

        with self.assertLogs("vision.speed.line_crossing", level="WARNING") as cm:
            est.update(99, (999, 999), 151)  # any update() call drives the expiry check

        messages = "\n".join(cm.output)
        self.assertIn("Track 10 timed out: crossed the entry line 51 frames ago, "
                      "was last actually detected 51 frames ago (confidence 0.13 at that point)", messages)
        self.assertIn("Track 11 timed out: crossed the entry line 51 frames ago, "
                      "was last actually detected 1 frames ago (confidence unknown at that point)", messages)

    def test_timeout_log_flags_a_track_first_detected_past_the_entry_line(self) -> None:
        """A vehicle first detected after the entry line can only ever cross
        exit; the timeout warning must say so, since the fix (moving the entry
        line) is different from that for a lost ID. One first detected before
        the entry line must not get the note."""
        est = SpeedEstimator(ENTRY_LINE, EXIT_LINE, zone_distance_m=22, video_fps=30, timeout_frames=50)

        # Track 20: first detected at y=150, already past the entry line (y=100).
        est.update(20, (100, 150), 10)
        est.update(20, (100, 290), 11)
        est.update(20, (100, 310), 12)  # crosses exit, never saw entry

        # Track 21: first detected at y=50, before the entry line, then
        # crosses entry and goes silent.
        est.update(21, (100, 50), 10)
        est.update(21, (100, 110), 11)

        with self.assertLogs("vision.speed.line_crossing", level="WARNING") as cm:
            est.update(99, (999, 999), 80)

        by_track = {line.split("Track ")[1].split(" ")[0]: line for line in cm.output}
        self.assertIn("first detected AFTER the entry line", by_track["20"])
        self.assertNotIn("first detected AFTER the entry line", by_track["21"])

    def test_speed_outside_plausibility_window_is_flagged_implausible(self) -> None:
        est = SpeedEstimator(ENTRY_LINE, EXIT_LINE, zone_distance_m=22, video_fps=30)
        self.assertIsNone(est.update(5, (100, 90), 100))
        self.assertIsNone(est.update(5, (100, 110), 101))  # crosses entry
        record = est.update(5, (100, 310), 102)  # crosses exit one frame later

        self.assertIsNotNone(record)
        self.assertEqual(record.elapsed_frames, 1)
        self.assertGreater(record.speed_kmh, 150)
        self.assertEqual(record.status, "implausible")


if __name__ == "__main__":
    unittest.main()
