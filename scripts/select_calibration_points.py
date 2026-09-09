"""Interactive tool to pick calibration points on a video frame.

Displays one frame and lets the admin click 4 ground-plane quadrilateral
points (FR-06): P1 far-left, P2 far-right, P3 near-right, P4 near-left. The
entry and exit lines (FR-08) are derived automatically from those same 4
points -- entry = P1->P2 (the far edge), exit = P4->P3 (the near edge) --
because the quadrilateral itself IS the road area between the two
measurement lines; there is no separate line to click. This also guarantees
the lines are always transverse to the road (an edge of the calibrated
quad), which a freehand click could get wrong.

This script only collects and displays pixel coordinates -- it does not
compute a homography or validate geometry; that is FR-06's acceptance
criteria and belongs to a later M0.4 step.

Coordinates are always reported in the video's ORIGINAL resolution, even
though the frame is displayed scaled down to fit the screen, because
calibration must match the resolution the worker actually processes at
(FR-06 acceptance: "calibration is only valid at that resolution").
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "outputs" / "calibration"

# Fits comfortably inside a laptop-sized screen without upscaling small
# videos; only ever scales DOWN (see ScreenFitDisplay.scale below).
DEFAULT_MAX_DISPLAY_WIDTH = 1600
DEFAULT_MAX_DISPLAY_HEIGHT = 900

# Non-negotiable per calibration guidance: an earlier DTNTF calibration
# attempt placed P2 at y=8, 8px from the top edge, and had to be redone.
# Rejecting the click at the source is more reliable than relying on a
# manual screenshot review to catch this after the fact.
MIN_EDGE_MARGIN_PX = 60

QUAD_COLOR = (0, 255, 255)   # yellow (BGR) -- the two side edges (curb / wall)
ENTRY_COLOR = (255, 0, 0)    # blue -- P1->P2, the far edge
EXIT_COLOR = (0, 0, 255)     # red -- P4->P3, the near edge
POINT_RADIUS = 6
LINE_THICKNESS = 2

POINT_LABEL_FONT = cv2.FONT_HERSHEY_SIMPLEX
POINT_LABEL_SCALE = 0.6
POINT_LABEL_THICKNESS = 2

BANNER_FONT = cv2.FONT_HERSHEY_SIMPLEX
BANNER_SCALE = 0.55
BANNER_THICKNESS = 1
BANNER_BG_COLOR = (0, 0, 0)
BANNER_BG_ALPHA = 0.6  # semi-transparent: points/lines near the top or bottom edge must stay visible under the banner
BANNER_TEXT_COLOR = (255, 255, 255)
BANNER_PADDING = 8

WINDOW_NAME = "select_calibration_points"

# Order matters (see CLAUDE.md working-instruction on point order): clockwise
# starting from far-left, so every calibration this tool produces is
# consistent regardless of who runs it. Entry/exit lines are edges of this
# same quadrilateral (P1->P2, P4->P3), not separate clicks -- see module
# docstring.
QUAD_INSTRUCTIONS = [
    "Click P1: LEFT edge of road at the FAR position (where entry line meets the left curb)",
    "Click P2: RIGHT edge of road at the FAR position (where entry line meets the right wall)",
    "Click P3: RIGHT edge of road at the NEAR position (where exit line meets the right wall)",
    "Click P4: LEFT edge of road at the NEAR position (where exit line meets the left curb)",
]
DONE_INSTRUCTION = (
    "All 4 points placed. Entry (P1->P2, blue) and exit (P4->P3, red) lines "
    "derived automatically. Config printed below and frame saved. Press 'r' to redo, 'q' to quit."
)


def load_frame(video_path: Path, frame_index: int) -> np.ndarray:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open {video_path}")

    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if frame_count > 0 and not (0 <= frame_index < frame_count):
        cap.release()
        raise ValueError(f"frame index {frame_index} out of range (video has {frame_count} frames)")

    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"Could not read frame {frame_index} from {video_path}")

    return frame


class CalibrationSession:
    """Holds the points collected so far and renders them onto a frame.

    Pure state + drawing -- no mouse/window handling, so it can be exercised
    directly (e.g. from a test) without a real display.
    """

    def __init__(self, base_frame: np.ndarray) -> None:
        self.base_frame = base_frame
        self.quad_points: list[tuple[int, int]] = []
        self.last_rejection: str | None = None

    def is_complete(self) -> bool:
        return len(self.quad_points) == 4

    def _margin_violation(self, x: int, y: int) -> str | None:
        """None if (x, y) is at least MIN_EDGE_MARGIN_PX from every frame
        edge, else a message naming which edge(s) it's too close to."""
        frame_h, frame_w = self.base_frame.shape[:2]
        violations = []
        if x < MIN_EDGE_MARGIN_PX:
            violations.append(f"LEFT edge ({x}px, need {MIN_EDGE_MARGIN_PX}px)")
        if x > frame_w - 1 - MIN_EDGE_MARGIN_PX:
            violations.append(f"RIGHT edge ({frame_w - 1 - x}px, need {MIN_EDGE_MARGIN_PX}px)")
        if y < MIN_EDGE_MARGIN_PX:
            violations.append(f"TOP edge ({y}px, need {MIN_EDGE_MARGIN_PX}px)")
        if y > frame_h - 1 - MIN_EDGE_MARGIN_PX:
            violations.append(f"BOTTOM edge ({frame_h - 1 - y}px, need {MIN_EDGE_MARGIN_PX}px)")
        if not violations:
            return None
        return "REJECTED (too close to " + ", ".join(violations) + ") -- click again"

    def add_point(self, x: int, y: int) -> None:
        """Append a click to the quadrilateral, unless it violates the
        MIN_EDGE_MARGIN_PX edge margin, in which case it's rejected (see
        last_rejection) and the same point must be clicked again. No-op once
        4 points are placed."""
        if len(self.quad_points) >= 4:
            return
        violation = self._margin_violation(x, y)
        if violation:
            self.last_rejection = violation
            return
        self.last_rejection = None
        self.quad_points.append((x, y))

    def reset(self) -> None:
        self.quad_points.clear()
        self.last_rejection = None

    @property
    def entry_line(self) -> list[tuple[int, int]]:
        """Far edge of the quad, P1->P2. Empty until all 4 points are placed."""
        return [self.quad_points[0], self.quad_points[1]] if self.is_complete() else []

    @property
    def exit_line(self) -> list[tuple[int, int]]:
        """Near edge of the quad, P4->P3. Empty until all 4 points are placed."""
        return [self.quad_points[3], self.quad_points[2]] if self.is_complete() else []

    def current_instruction(self) -> str:
        if len(self.quad_points) < 4:
            return QUAD_INSTRUCTIONS[len(self.quad_points)]
        return DONE_INSTRUCTION

    def to_config(self) -> dict:
        return {
            "image_points": [list(p) for p in self.quad_points],
            "entry_line": [list(p) for p in self.entry_line],
            "exit_line": [list(p) for p in self.exit_line],
        }

    def _coordinate_lines(self) -> list[str]:
        lines = []
        if self.quad_points:
            points_str = ", ".join(f"P{i + 1}={p}" for i, p in enumerate(self.quad_points))
            lines.append(f"Quad: {points_str}")
        if self.is_complete():
            lines.append(f"Entry line (P1->P2): {self.entry_line[0]}, {self.entry_line[1]}")
            lines.append(f"Exit line (P4->P3): {self.exit_line[0]}, {self.exit_line[1]}")
        return lines

    def render(self) -> np.ndarray:
        """Draw everything collected so far onto a fresh copy of the base
        frame, at the frame's ORIGINAL resolution. Caller resizes for display."""
        canvas = self.base_frame.copy()

        for i, (x, y) in enumerate(self.quad_points):
            cv2.circle(canvas, (x, y), POINT_RADIUS, QUAD_COLOR, cv2.FILLED)
            cv2.putText(canvas, f"P{i + 1}", (x + POINT_RADIUS + 4, y - POINT_RADIUS - 4),
                        POINT_LABEL_FONT, POINT_LABEL_SCALE, QUAD_COLOR, POINT_LABEL_THICKNESS, cv2.LINE_AA)

        if self.is_complete():
            # Side edges (curb / wall) in yellow; entry/exit edges recoloured
            # to match ENTRY_COLOR/EXIT_COLOR so the two measurement lines
            # are visually distinct from the rest of the quad outline.
            p1, p2, p3, p4 = self.quad_points
            cv2.line(canvas, p2, p3, QUAD_COLOR, LINE_THICKNESS, cv2.LINE_AA)   # right wall
            cv2.line(canvas, p4, p1, QUAD_COLOR, LINE_THICKNESS, cv2.LINE_AA)  # left curb
            cv2.line(canvas, p1, p2, ENTRY_COLOR, LINE_THICKNESS, cv2.LINE_AA)  # entry
            cv2.line(canvas, p4, p3, EXIT_COLOR, LINE_THICKNESS, cv2.LINE_AA)   # exit
        else:
            for i in range(1, len(self.quad_points)):
                cv2.line(canvas, self.quad_points[i - 1], self.quad_points[i], QUAD_COLOR, LINE_THICKNESS, cv2.LINE_AA)

        instruction_lines = [self.current_instruction(), f"Points placed: {len(self.quad_points)}/4   |   'r' reset   |   'q' quit"]
        if self.last_rejection:
            instruction_lines.append(self.last_rejection)
        _draw_text_block(canvas, instruction_lines, top_y=0)

        coord_lines = self._coordinate_lines()
        if coord_lines:
            block_h = _text_block_height(coord_lines)
            _draw_text_block(canvas, coord_lines, top_y=canvas.shape[0] - block_h)

        return canvas


def _text_block_height(lines: list[str]) -> int:
    height = BANNER_PADDING
    for line in lines:
        (_, text_h), baseline = cv2.getTextSize(line, BANNER_FONT, BANNER_SCALE, BANNER_THICKNESS)
        height += text_h + baseline + BANNER_PADDING
    return height


def _draw_text_block(canvas: np.ndarray, lines: list[str], top_y: int) -> None:
    """Draw a semi-transparent banner spanning the frame width with one line
    of text per line, top edge at `top_y`. Mutates `canvas` in place.

    Translucent, not solid, because points/lines can land near the top or
    bottom edge (e.g. a near-camera exit line), and a solid banner would
    silently hide them under the text instead of just being ugly.
    """
    height = _text_block_height(lines)
    overlay = canvas.copy()
    cv2.rectangle(overlay, (0, top_y), (canvas.shape[1], top_y + height), BANNER_BG_COLOR, cv2.FILLED)
    cv2.addWeighted(overlay, BANNER_BG_ALPHA, canvas, 1 - BANNER_BG_ALPHA, 0, dst=canvas)

    y = top_y + BANNER_PADDING
    for line in lines:
        (_, text_h), baseline = cv2.getTextSize(line, BANNER_FONT, BANNER_SCALE, BANNER_THICKNESS)
        y += text_h
        cv2.putText(canvas, line, (BANNER_PADDING, y), BANNER_FONT, BANNER_SCALE, BANNER_TEXT_COLOR,
                    BANNER_THICKNESS, cv2.LINE_AA)
        y += baseline + BANNER_PADDING


class CalibrationTool:
    """Owns the OpenCV window: maps display clicks to original-resolution
    coordinates, redraws on click/reset, and prints + saves on completion."""

    def __init__(self, frame: np.ndarray, output_path: Path, max_display_width: int, max_display_height: int) -> None:
        self.session = CalibrationSession(frame)
        self.output_path = output_path

        frame_h, frame_w = frame.shape[:2]
        self.scale = min(max_display_width / frame_w, max_display_height / frame_h, 1.0)
        self.display_size = (round(frame_w * self.scale), round(frame_h * self.scale))
        self._last_rendered: np.ndarray | None = None
        self._finalized = False

    def _to_original_coords(self, display_x: int, display_y: int) -> tuple[int, int]:
        frame_h, frame_w = self.session.base_frame.shape[:2]
        x = round(display_x / self.scale)
        y = round(display_y / self.scale)
        return min(max(x, 0), frame_w - 1), min(max(y, 0), frame_h - 1)

    def _on_mouse(self, event: int, x: int, y: int, flags: int, param) -> None:
        if event != cv2.EVENT_LBUTTONDOWN or self.session.is_complete():
            return
        orig_x, orig_y = self._to_original_coords(x, y)
        self.session.add_point(orig_x, orig_y)
        self._show()
        if self.session.is_complete() and not self._finalized:
            self._finalize()

    def _show(self) -> None:
        rendered = self.session.render()
        self._last_rendered = rendered
        display = rendered if self.scale == 1.0 else cv2.resize(rendered, self.display_size, interpolation=cv2.INTER_AREA)
        cv2.imshow(WINDOW_NAME, display)

    def _finalize(self) -> None:
        self._finalized = True
        config = self.session.to_config()

        print()
        print("=" * 60)
        print("CALIBRATION CONFIG (copy this into your calibration file)")
        print("=" * 60)
        print(json.dumps(config, indent=2))
        print("=" * 60)

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(self.output_path), self._last_rendered)
        print(f"\nAnnotated frame saved to {self.output_path}")

    def run(self) -> None:
        cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(WINDOW_NAME, self._on_mouse)
        self._show()

        while True:
            key = cv2.waitKey(20) & 0xFF
            if key == ord("q"):
                break
            if key == ord("r"):
                self.session.reset()
                self._finalized = False
                self._show()
            try:
                if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                    break
            except cv2.error:
                break

        cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Path to the video file")
    parser.add_argument("--frame-index", type=int, default=0, help="Frame index to use as the calibration canvas (default: 0, the first frame)")
    parser.add_argument(
        "--output", type=Path, default=None,
        help="Path to save the annotated calibration frame (default: outputs/calibration/<video-stem>_calibration_frame.jpg)",
    )
    parser.add_argument("--max-display-width", type=int, default=DEFAULT_MAX_DISPLAY_WIDTH, help="Max window width (image is scaled down, never up, to fit)")
    parser.add_argument("--max-display-height", type=int, default=DEFAULT_MAX_DISPLAY_HEIGHT, help="Max window height (image is scaled down, never up, to fit)")
    args = parser.parse_args()

    output_path = args.output or DEFAULT_OUTPUT_DIR / f"{args.video.stem}_calibration_frame.jpg"

    try:
        frame = load_frame(args.video, args.frame_index)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    print(f"Loaded frame {args.frame_index} from {args.video.name} ({frame.shape[1]}x{frame.shape[0]})")
    print("Click 4 road-quadrilateral points (P1 far-left, P2 far-right, P3 near-right, P4 near-left).")
    print("Entry line (P1->P2) and exit line (P4->P3) are derived automatically.")
    print(f"A click within {MIN_EDGE_MARGIN_PX}px of any frame edge is rejected -- click again.")
    print("Press 'r' to reset, 'q' to quit.")

    tool = CalibrationTool(frame, output_path, args.max_display_width, args.max_display_height)
    tool.run()


if __name__ == "__main__":
    main()
