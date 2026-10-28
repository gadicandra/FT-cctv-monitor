# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Line-crossing speed estimation (FR-12).

FR-13, timing source correctness: for file sources, elapsed time is
frame_index / fps because the script processes frames faster or slower than
real time. Using time.time() would measure processing speed, not video time,
and produce speeds wrong by a constant factor that is nearly impossible to
detect by watching the output.
"""
import logging
from dataclasses import dataclass

from vision.config import (
    DEFAULT_ZONE_TIMEOUT_FRAMES,
    MAX_PLAUSIBLE_SPEED_KMH,
    MIN_PLAUSIBLE_SPEED_KMH,
)

logger = logging.getLogger(__name__)

Point = tuple[float, float]
Line = tuple[Point, Point]


def _orientation(a: Point, b: Point, c: Point) -> int:
    """Sign of the cross product of (b - a) and (c - b): 1, -1, or 0 (collinear)."""
    value = (b[1] - a[1]) * (c[0] - b[0]) - (b[0] - a[0]) * (c[1] - b[1])
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def crosses_line(prev_point: Point, curr_point: Point, line_start: Point, line_end: Point) -> bool:
    """Return True if the segment prev_point->curr_point properly crosses the
    finite line segment line_start->line_end.

    "Properly" means prev and curr sit on strictly opposite sides of the
    line, and the crossing point falls within the line's own endpoints (not
    just its infinite extension). A point that lies exactly on the line --
    including a vehicle moving along the line rather than through it -- does
    not count as a crossing; without this, a track drifting parallel to the
    line would be flagged as repeatedly crossing it.
    """
    prev_side = _orientation(line_start, line_end, prev_point)
    curr_side = _orientation(line_start, line_end, curr_point)
    if prev_side == 0 or curr_side == 0 or prev_side == curr_side:
        return False

    line_start_side = _orientation(prev_point, curr_point, line_start)
    line_end_side = _orientation(prev_point, curr_point, line_end)
    return line_start_side != line_end_side


def crosses_line_carrying_forward(
    reference_point: Point, point: Point, line_start: Point, line_end: Point
) -> tuple[bool, Point]:
    """Like crosses_line, but for a point that lands exactly on the line
    (side == 0), the crossing decision is deferred rather than resolved as
    "no crossing".

    crosses_line() alone, called once per consecutive frame pair, can only
    see two points at a time -- if a track's position lands exactly on the
    line for one sampled frame, the real crossing gets split into
    (before, on-line) and (on-line, after), and *neither* pair has two
    points on strictly opposite sides, so crosses_line() correctly (per its
    own contract) reports no crossing for either -- silently losing a
    crossing that really happened. This function fixes that by not
    advancing its notion of "reference point" past an on-line point: an
    on-line point is treated as still on the side of whatever the last
    unambiguous point was, until a later point resolves clearly to one side
    or the other (works across any number of consecutive on-line points).

    Returns (crossed, next_reference_point) -- pass next_reference_point
    back in as reference_point on the following call. reference_point
    starts out as the track's first-ever point.
    """
    crossed = crosses_line(reference_point, point, line_start, line_end)
    if _orientation(line_start, line_end, point) != 0:
        return crossed, point
    return crossed, reference_point


def determine_direction(entry_line: Line, exit_line: Line, crossing_order: list[str]) -> str:
    """Return "direction_a" for entry-then-exit, "direction_b" for exit-then-entry.

    entry_line and exit_line are accepted for symmetry with the rest of this
    module's API; direction is fully determined by crossing_order, which must
    be ["entry", "exit"] or ["exit", "entry"].
    """
    order = list(crossing_order)
    if order == ["entry", "exit"]:
        return "direction_a"
    if order == ["exit", "entry"]:
        return "direction_b"
    raise ValueError(f"invalid crossing order: {crossing_order!r}")


@dataclass
class SpeedRecord:
    track_id: int
    direction: str
    entry_frame: int
    exit_frame: int
    elapsed_frames: int
    elapsed_seconds: float
    speed_mps: float
    speed_kmh: float
    status: str  # "plausible" or "implausible" -- FR-12 plausibility window
    vehicle_class: str | None = None  # class label at the frame the zone completed


@dataclass
class _PendingTrack:
    # Separate reference points per line (not one shared prev_point): a
    # point can land exactly on one line without being on the other, and
    # crosses_line_carrying_forward's carry-forward must be tracked
    # independently for each.
    entry_reference_point: Point
    exit_reference_point: Point
    entry_frame: int | None = None
    exit_frame: int | None = None
    completed: bool = False
    vehicle_class: str | None = None
    # Detection confidence at the most recent update() call -- a value
    # close to the class's confidence floor right before this track goes
    # silent points at motion blur pushing detection below threshold; a
    # comfortably high value instead points at something else entirely
    # (occlusion, leaving the frame) since confidence tuning wouldn't help.
    last_confidence: float | None = None
    # Frame index of this track's most recent update() call -- distinct
    # from entry_frame/exit_frame (when it crossed a line). Lets expiry
    # logging tell "the tracker stopped reporting this ID early" (last_seen
    # frozen well before the timeout fires) apart from "this ID kept being
    # detected every frame but never geometrically reached the other line"
    # (last_seen stays right up against the current frame).
    last_seen_frame: int = 0
    # True when this ID's very first detection was already past the entry
    # line (on the exit line's side of it). Such a track can never record an
    # entry crossing, however well it is tracked afterwards -- usually
    # because the vehicle was too small/far to be detected any earlier.
    born_past_entry: bool = False


class SpeedEstimator:
    """Line-crossing speed estimator (FR-12): one speed record per vehicle
    per zone traversal, in either direction."""

    def __init__(
        self,
        entry_line: Line,
        exit_line: Line,
        zone_distance_m: float,
        video_fps: float,
        timeout_frames: int = DEFAULT_ZONE_TIMEOUT_FRAMES,
    ) -> None:
        self.entry_line = entry_line
        self.exit_line = exit_line
        self.zone_distance_m = zone_distance_m
        self.video_fps = video_fps
        self.timeout_frames = timeout_frames
        self._tracks: dict[int, _PendingTrack] = {}
        # FR-12: "silent partial measurements are a defect" -- discarding a
        # timed-out track must not also make it invisible to reporting, so
        # every expiry is recorded here for the caller's summary.
        self.timed_out_tracks: list[int] = []

    def pending_track_ids(self) -> list[int]:
        """Track IDs that have crossed one line but not completed the zone
        yet -- may still complete, or may later time out. Useful at
        end-of-video, when a still-pending track will never get the chance
        to formally time out (no more frames will call update() for it)."""
        return [
            track_id
            for track_id, track in self._tracks.items()
            if not track.completed and (track.entry_frame is not None or track.exit_frame is not None)
        ]

    def update(
        self,
        track_id: int,
        ground_contact_point: Point,
        frame_index: int,
        vehicle_class: str | None = None,
        confidence: float | None = None,
    ) -> SpeedRecord | None:
        """Feed one frame's ground-contact point for one track. Returns a
        SpeedRecord the frame the zone traversal completes, else None.

        vehicle_class is optional and purely for reporting -- it is stamped
        onto the eventual SpeedRecord using whatever value was passed on the
        completing call, it plays no role in the crossing/timeout logic
        (FR-12 is keyed on track ID, not class; class-flip instability is a
        known, separate issue -- see CLAUDE.md). confidence is likewise only
        for the timeout warning's diagnostics -- see _PendingTrack.last_confidence."""
        self._expire_timed_out_tracks(frame_index)

        track = self._tracks.get(track_id)
        if track is None:
            self._tracks[track_id] = _PendingTrack(
                entry_reference_point=ground_contact_point,
                exit_reference_point=ground_contact_point,
                vehicle_class=vehicle_class,
                last_seen_frame=frame_index,
                last_confidence=confidence,
                born_past_entry=self._is_past_entry(ground_contact_point),
            )
            return None
        if track.completed:
            return None

        track.last_seen_frame = frame_index
        track.vehicle_class = vehicle_class
        track.last_confidence = confidence
        crossed_entry, track.entry_reference_point = crosses_line_carrying_forward(
            track.entry_reference_point, ground_contact_point, *self.entry_line
        )
        crossed_exit, track.exit_reference_point = crosses_line_carrying_forward(
            track.exit_reference_point, ground_contact_point, *self.exit_line
        )

        if track.entry_frame is None and track.exit_frame is None:
            if crossed_entry:
                track.entry_frame = frame_index
            elif crossed_exit:
                track.exit_frame = frame_index
            return None

        if track.entry_frame is not None:
            if crossed_exit:
                record = self._build_record(track_id, track.entry_frame, frame_index, ["entry", "exit"], vehicle_class)
                track.completed = True
                return record
            if crossed_entry:
                # Reversal (FR-12): crossed entry again before ever reaching
                # exit. Restart the pending attempt at the new frame instead
                # of producing a record for the aborted pass.
                track.entry_frame = frame_index
            return None

        # track.exit_frame is not None (exit crossed first -- direction_b in progress)
        if crossed_entry:
            record = self._build_record(track_id, frame_index, track.exit_frame, ["exit", "entry"], vehicle_class)
            track.completed = True
            return record
        if crossed_exit:
            track.exit_frame = frame_index
        return None

    def _build_record(
        self,
        track_id: int,
        entry_frame: int,
        exit_frame: int,
        crossing_order: list[str],
        vehicle_class: str | None = None,
    ) -> SpeedRecord:
        direction = determine_direction(self.entry_line, self.exit_line, crossing_order)
        elapsed_frames = abs(exit_frame - entry_frame)
        elapsed_seconds = elapsed_frames / self.video_fps
        speed_mps = self.zone_distance_m / elapsed_seconds
        speed_kmh = speed_mps * 3.6
        status = (
            "plausible"
            if MIN_PLAUSIBLE_SPEED_KMH <= speed_kmh <= MAX_PLAUSIBLE_SPEED_KMH
            else "implausible"
        )
        return SpeedRecord(
            track_id=track_id,
            direction=direction,
            entry_frame=entry_frame,
            exit_frame=exit_frame,
            elapsed_frames=elapsed_frames,
            elapsed_seconds=elapsed_seconds,
            speed_mps=speed_mps,
            speed_kmh=speed_kmh,
            vehicle_class=vehicle_class,
            status=status,
        )

    def _is_past_entry(self, point: Point) -> bool:
        """Whether a point is already on the exit line's side of the entry
        line. A point exactly on the entry line counts as not past it."""
        exit_midpoint = (
            (self.exit_line[0][0] + self.exit_line[1][0]) / 2,
            (self.exit_line[0][1] + self.exit_line[1][1]) / 2,
        )
        side = _orientation(*self.entry_line, point)
        return side != 0 and side == _orientation(*self.entry_line, exit_midpoint)

    def _expire_timed_out_tracks(self, current_frame_index: int) -> None:
        """FR-12: a track that crossed one line but never reaches the other
        within timeout_frames is discarded -- no record, ever, for that pass.

        This is the only place a discard like this becomes visible at all
        (nothing else in the pipeline logs it) -- logged at WARNING so it
        shows up with zero logging configuration, since this is frequently
        the tracker losing or switching a fast-moving vehicle's ID rather
        than the vehicle genuinely never finishing the crossing (see
        CLAUDE.md's "fragmentation-type ID switch" known issue).
        """
        expired = [
            track_id
            for track_id, track in self._tracks.items()
            if not track.completed
            and (track.entry_frame is not None or track.exit_frame is not None)
            and current_frame_index - (track.entry_frame if track.entry_frame is not None else track.exit_frame)
            > self.timeout_frames
        ]
        for track_id in expired:
            track = self._tracks[track_id]
            crossed_line = "entry" if track.entry_frame is not None else "exit"
            pending_since = track.entry_frame if track.entry_frame is not None else track.exit_frame
            frames_since_last_seen = current_frame_index - track.last_seen_frame
            # frames_since_last_seen near 0: the tracker kept reporting this
            # same ID every frame right up to the timeout -- it never lost
            # the ID, the vehicle just never geometrically reached the other
            # line (a different problem: line placement, occlusion, or it
            # genuinely turned off before crossing). frames_since_last_seen
            # close to the "pending" duration below: the tracker stopped
            # reporting this ID well before timeout -- the actual signature
            # of a lost/switched ID.
            confidence_str = f"{track.last_confidence:.2f}" if track.last_confidence is not None else "unknown"
            born_past_entry_note = (
                " This ID was first detected AFTER the entry line, so its entry crossing could never "
                "be seen -- usually the vehicle was too small/far to detect any earlier; if this is "
                "frequent, move the entry line closer to the camera."
                if track.born_past_entry else ""
            )
            logger.warning(
                "Track %s timed out: crossed the %s line %s frames ago, was last actually detected "
                "%s frames ago (confidence %s at that point) -- no speed record (FR-12). A large "
                "'last detected' gap means the tracker lost/switched this ID early (e.g. a fast-moving "
                "vehicle); a small one means this ID was tracked the whole time but never reached the "
                "other line. A confidence value close to this class's threshold suggests motion blur "
                "pushed detection below it; a comfortably high one points elsewhere (occlusion, leaving frame).%s",
                track_id, crossed_line, current_frame_index - pending_since, frames_since_last_seen, confidence_str,
                born_past_entry_note,
            )
            del self._tracks[track_id]
            self.timed_out_tracks.append(track_id)
