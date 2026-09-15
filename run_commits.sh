#!/bin/bash
git checkout -b feature/m0.4-calibration-and-speed

# 1
git add CLAUDE.md || true
git commit -m "docs: add CLAUDE.md with agent instructions and milestone scope

- Define current milestone, out-of-scope boundaries, and project conventions
- Enforce FR-23 (vision/ must not import HTTP/ORM dependencies)
- Establish working style rules for incremental development" || true

# 2
git add PRD.md || true
git commit -m "docs: add PRD v2.0 as project specification

- Complete product requirements with numbered FR-xx and acceptance criteria
- Define milestone stages M0 through M3 with hard gates
- Add calibration as full feature area (absent from v1.0)
- Add accuracy evaluation protocol, security requirements, and data model
- Add camera placement requirements and speed estimation design" || true

# 3
git add .gitignore || true
git commit -m "chore: add .gitignore

- Exclude .venv/, models/, datasets/videos/, outputs/, __pycache__
- Exclude snapshots, reference frames, and IDE files
- Never commit weights, video files, or credentials" || true

# 4
git add pyproject.toml || true
git commit -m "chore: add pyproject.toml with pinned dependencies

- Pin ultralytics, opencv-python, supervision, numpy versions
- Exclude torch/torchvision from manifest (install varies by CPU/GPU)
- Document torch installation in README instead" || true

# 5
git add vision/__init__.py vision/config.py || true
git commit -m "feat(vision): add config module with vehicle class IDs and defaults

- Define COCO class IDs for car (2) and motorcycle (3)
- Set default model path, confidence threshold, and inference size
- Single source of truth for constants — no hardcoded literals elsewhere" || true

# 6
git add scripts/verify_setup.py || true
git commit -m "feat(scripts): add environment verification script

- Check Python version, package versions, CUDA availability
- Load YOLO model from explicit path models/yolo11n.pt
- Print vehicle class names from model's own class map to verify ID mapping
- Fail clearly if weight file is missing" || true

# 7
git add scripts/inspect_video.py || true
git commit -m "feat(scripts): add video metadata inspection tool

- Report resolution, FPS, frame count, codec, duration for each video
- Compare OpenCV duration vs ffprobe duration to catch VFR files
- Flag discrepancies exceeding 1% threshold per FR-13
- Critical for catching wrong FPS metadata before speed estimation" || true

# 8
git add scripts/extract_frames.py || true
git commit -m "feat(scripts): add frame extraction tool for visual inspection

- Extract frames at specified indices (default: first, middle, last)
- Save to outputs/frames/ for manual review
- Used to assess camera angle and footage suitability per PRD section 7" || true

# 9
git add vision/video/__init__.py vision/video/capture.py || true
git commit -m "feat(vision): add video capture abstraction

- VideoCapture class wrapping OpenCV with proper resource cleanup
- Expose fps, resolution, frame_count as properties
- Fail with clear error on missing file or failed open
- Local file support only (RTSP deferred to M1)" || true

# 10
git add scripts/play_video.py || true
git commit -m "feat(scripts): add video playback script

- Support cv2.imshow display (quit on 'q') and headless file output
- Selectable via --display / --no-display CLI flag
- Both paths verified working for environments with and without display" || true

# 11
git add vision/detection/__init__.py vision/detection/detector.py || true
git commit -m "feat(vision): add vehicle detector with per-class confidence thresholds

- YOLO wrapper filtered to car and motorcycle only
- Per-class thresholds: car >= 0.20, motorcycle >= 0.12
- Global YOLO confidence set to 0.10 to prevent premature filtering
- Return detections in original frame coordinates regardless of inference size
- Satisfies FR-09 (vehicle detection with configurable threshold)" || true

# 12
git add vision/video/annotate.py || true
git commit -m "feat(vision): add frame annotation module

- Draw bounding boxes, class labels, confidence scores
- Draw dual FPS overlay: video FPS and processing FPS as separate labeled values
- Processing FPS uses 30-frame moving average for readability
- FPS distinction documented: video FPS for timing, processing FPS for performance" || true

# 13
git add scripts/detect_frame.py || true
git commit -m "feat(scripts): add single-frame detection test tool

- Detect and annotate one frame by index for rapid threshold tuning
- Save annotated JPEG to outputs/ for visual review
- Iteration on one frame takes seconds vs minutes on full video" || true

# 14
git add scripts/analyze_detections.py || true
git commit -m "feat(scripts): add detection analysis and low-confidence crop tool

- Print confidence distribution per class in histogram buckets
- Save 20 lowest-confidence crops per class for manual review
- Filename format: {class}_{confidence}_frame{N}.jpg for traceability
- Used to determine per-class thresholds from real data" || true

# 15
git add scripts/run_offline.py || true
git commit -m "feat(scripts): add full offline detection pipeline (M0.2)

- Read video, detect vehicles, annotate frames, write output video
- CLI args: input, output, confidence threshold, display toggle
- End-of-run summary: total frames, wall-clock time, avg FPS, detections by class
- Satisfies M0.2 definition of done" || true

# 16
git add docs/quickstart.md || true
git commit -m "docs: add quickstart guide for running the project

- Step-by-step from clone to first annotated video output
- Every command copy-pasteable with real paths
- Covers environment setup, model download, video prep, all scripts
- Troubleshooting for common issues encountered during M0.2" || true

# 17
git add vision/tracking/__init__.py vision/tracking/tracker.py || true
git commit -m "feat(vision): add ByteTrack vehicle tracker via Ultralytics

- model.track(persist=True) with ByteTrack for stable ID assignment
- Per-class confidence thresholds preserved through tracking pipeline
- Extract track ID, class, confidence, bbox, and ground-contact point
- Ground-contact point = bottom-centre of bbox (FR-11: approximates
  tyre contact on road plane, avoids class-dependent centroid height error)" || true

# 18
git add scripts/test_tracking.py || true
git commit -m "feat(scripts): add tracking verification on frame sequence

- Process 90 consecutive frames with per-ID consistent colors
- Draw trail of ground-contact points for visual stability check
- Print per-frame track ID presence log for manual audit
- Smooth trail = stable tracking, jump in trail = ID switch" || true

# 19
git add vision/video/annotate.py || true
git commit -m "feat(vision): add tracking trail visualization to annotator

- Draw last 30 ground-contact points as fading trail per track ID
- Consistent color per ID across frames
- Trail drawn under bounding box for visual clarity
- Makes ID switches immediately visible as position jumps" || true

# 20
git add scripts/run_offline.py || true
git commit -m "feat(scripts): integrate tracking into offline pipeline

- Switch from detection-only to tracked mode with persistent IDs
- Add to summary: unique track count, short tracks, avg track duration
- Output video shows bbox with ID, class, trail, and dual FPS
- Compare processing FPS to M0.2 baseline for overhead measurement" || true

# 21
git add scripts/audit_tracking.py || true
git commit -m "feat(scripts): add tracking stability audit tool (M0.3 hard gate)

- Per-track report: frame range, gaps, class consistency, avg box area
- Flag potential ID switches via heuristics:
  box area change >60%, position jump >20% frame width, class change
- Result: 0 position jumps, 3 class-flip tracks, 4 box-area jumps
  (all verified as false alarms, not real ID switches)
- M0.3 hard gate passed: zero confirmed ID switches" || true

# 22
git add tests/unit/test_ground_contact.py || true
git commit -m "test: add unit tests for ground-contact point calculation (FR-11)

- Verify bottom-centre computation: (x_center, y_bottom) not centroid
- Edge cases: box at frame corner, box at frame boundary
- Assert ground_contact_y > centroid_y for any box with height > 0" || true

# 23
git add docs/progress.md || true
git commit -m "docs: add M0.2 and M0.3 progress records

- M0.2: video metadata, confirmed FPS, threshold decisions with rationale,
  processing FPS baseline, truck misclassification finding
- M0.3: zero ID switches confirmed, class-flip vs real switch analysis,
  ByteTrack overhead measured, tracking trail as verification method" || true

# 24
git add scripts/select_calibration_points.py || true
git commit -m "feat(scripts): add interactive calibration point selection tool

- Click 4 road-surface points to define calibration quadrilateral
- Entry line (P1→P2) and exit line (P4→P3) derived automatically
- On-screen instructions guide point placement order
- Coordinates in original resolution regardless of display scaling
- Save annotated frame as verification artifact" || true

# 25
git add vision/calibration/__init__.py vision/calibration/homography.py || true
git commit -m "feat(vision): add homography computation and validation

- compute_homography: 4 image points → 3x3 perspective transform matrix
- pixel_to_world: transform image coordinates to metric ground plane
- compute_zone_distance: real-world distance between entry/exit lines
- validate_quadrilateral: reject non-convex or degenerate shapes (FR-06)
- Reprojection error check: reject if any point exceeds 2px (FR-06)" || true

# 26
git add tests/unit/test_homography.py || true
git commit -m "test: add unit tests for homography and quadrilateral validation

- Known-answer test with hand-calculable points
- Reprojection error near-zero for input points
- Non-convex quadrilateral correctly rejected
- pixel_to_world maps input corners to expected world coordinates" || true

# 27
git add vision/speed/__init__.py vision/speed/line_crossing.py || true
git commit -m "feat(vision): add line-crossing speed estimation (FR-12, FR-13)

- crosses_line: proper segment intersection via orientation test
- SpeedEstimator: track per-vehicle entry/exit crossings by frame index
- Speed = zone_distance_m / (elapsed_frames / video_fps) * 3.6
- File-source timing uses frame_index/fps only, never wall-clock (FR-13)
- Plausibility window 3-150 km/h, timeout for incomplete crossings
- Bidirectional support: entry→exit = direction_a, exit→entry = direction_b" || true

# 28
git add tests/unit/test_line_crossing.py tests/unit/test_timing.py || true
git commit -m "test: add unit tests for crossing detection and timing source

- crosses_line: horizontal line, parallel movement, near-miss cases
- SpeedEstimator: known-answer speed calculation (22m/1.5s = 52.8 km/h)
- Timeout produces no record, reverse direction works, implausible flagged
- FR-13: frame-based timing vs wall-clock produces different results" || true

# 29
git add configs/cameras/dtntf.json || true
git commit -m "feat(config): add DTNTF camera calibration configuration

- Calibration points from manual selection on Video_DTNTF_2.mp4
- world_width_m: 6.0 (measured), world_height_m: 25.0 (measured)
- Zone distance: 12.97m (computed via homography — entry line moved
  into detector range after discovering YOLO blindspot at far depth)
- video_fps: 29.583333 (verified via ffprobe frame-accurate count)
- Frame resolution: 1464x828" || true

# 30
git add scripts/run_speed.py || true
git commit -m "feat(scripts): add speed estimation pipeline (M0.4)

- Load camera config, run detection + tracking + speed estimation
- Filter ghost tracks by displacement threshold (<100px excluded)
- Draw entry/exit lines, calibration overlay, speed labels on completion
- Write speed records CSV and print end-of-run summary
- Speed label appears only after vehicle completes zone, not before" || true

# 31
git add vision/speed/line_crossing.py tests/unit/test_line_crossing.py || true
git commit -m "fix(vision): handle on-the-line edge case in crosses_line

- Points landing exactly on the line (side=0) were silently missed
- Fix: treat side=0 as previous nonzero side until next clear crossing
- Recovers 2 additional vehicles that were lost to this edge case
- Add 3 unit tests: on-line then cross, on-line then same side, multiple" || true

# 32
git add vision/config.py || true
git commit -m "feat(vision): add speed plausibility and timeout constants to config

- MIN_PLAUSIBLE_SPEED_KMH, MAX_PLAUSIBLE_SPEED_KMH for FR-12 window
- DEFAULT_ZONE_TIMEOUT_FRAMES for incomplete crossing cleanup
- Centralized in config, not hardcoded in speed module" || true

# 33
git add docs/progress.md || true
git commit -m "docs: add M0.4 progress record

- Three calibration iterations with root cause analysis for each
- Detector blindspot discovery: entry line moved into detection range
- Zone distance 12.97m (computed via homography, timing error ~2.9%)
- crosses_line() edge case bug and fix documented
- Ghost track filtering: 27 parked motorcycles excluded
- Speed results: 5/6 vehicles complete, 20.0-33.7 km/h, all plausible
- Five known limitations carried forward to M0.5" || true

# 34
git add CLAUDE.md || true
git commit -m "docs: update CLAUDE.md to M0.5 scope

- Current milestone: M0.5 accuracy validation
- In scope: ground truth, holdout run, MAE/MAPE/RMSE/bias, per-class
- Known issues from M0.3 and M0.4 consolidated
- Hard gate: MAE ≤ 5 km/h, MAPE ≤ 12%, bias within ±1.5 km/h" || true

# Push the branch
git push -u origin feature/m0.4-calibration-and-speed || true

