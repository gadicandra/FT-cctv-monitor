# Camera Calibration Guide

This guide walks through calibrating a camera in the Smart CCTV Admin UI.
No coding knowledge is required — everything below is done by clicking in
the browser. Budget about 10–15 minutes per camera.

> **Note (2026-09-30):** the screenshots below show the Admin UI's older
> visual theme (top navbar, glassmorphism cards). The UI was redesigned
> since (left sidebar navigation with a mobile hamburger drawer, a
> black/white/yellow/navy color system, dark/light mode, a Fullscreen
> button on the calibration canvas) — see `docs/progress.md` for that
> work. The wizard's steps, fields, and workflow described here are
> unchanged; only the chrome around them looks different now. Screenshots
> have not been re-captured.

## What calibration actually does

The camera sees a road in pixels. Speed estimation needs real-world
metres. Calibration is the one-time step that tells the system: "this
rectangle of road, as seen by the camera, is actually _W_ metres wide and
_H_ metres long" — from that, the system can convert pixel movement into
km/h for every vehicle that crosses it afterward.

You will need, from a real, on-site measurement (tape measure or
measuring wheel — not a guess):

- The real-world **width** and **length** (in metres) of a flat
  rectangular patch of road, visible in the camera's frame, with four
  corners you can point to on the video.
- Where you want the **entry line** and **exit line** of the speed
  measurement zone to be, on that same patch of road.

## Before you start

The camera must already be registered in the Admin UI (**Cameras** page →
**+ Add Camera**) with its video file placed under `datasets/videos/`. If
you haven't done that yet, do it first — it takes under a minute.

![Empty camera list](images/calibration/01-cameras-empty.png)

Fill in the camera's name, location, speed limit, source file path, and
the two direction labels (e.g. `masuk` / `keluar`), then submit.

![Add Camera form filled in](images/calibration/02-add-camera-form.png)

The camera now appears on the **Cameras** page with a **Calibrate**
button.

![Camera registered](images/calibration/03-camera-registered.png)

## Step 1 — Open the wizard and capture a reference frame

Click **Calibrate** on the camera's card. The wizard opens on **Step 1**.

![Wizard step 1, no frame yet](images/calibration/04-wizard-step1.png)

Click **Capture Reference Frame**. This grabs one still frame from the
camera's video source and displays it — this still frame is what you'll
click points on in the next steps.

![Wizard step 2, frame captured, no points yet](images/calibration/05-wizard-step2-empty.png)

## Step 2 — Mark the ground-plane quadrilateral

Pick four points that form a rectangle **flat on the road surface** —
not on a wall, curb, or anything raised above the ground. Common choice:
the four corners of a lane-marking rectangle, or a rectangle bounded by
two physical lines you've measured on-site.

Click the four corners **in this exact order** — the sidebar tells you
which one is next:

1. **P1 — far-left**
2. **P2 — far-right**
3. **P3 — near-right**
4. **P4 — near-left**

("Far" = further from the camera / higher up in the frame. "Near" =
closer to the camera / lower in the frame.)

![All 4 quadrilateral points placed](images/calibration/06-wizard-quad-done.png)

If you click a point in the wrong place, use **Undo point** to remove the
last one, or **Reset all** to start over.

## Step 3 — Mark the entry line

The entry line is where a vehicle is considered to have **entered** the
speed measurement zone. Click its two endpoints.

![Entry line placed, moving to exit line](images/calibration/07-wizard-entry-done.png)

## Step 4 — Mark the exit line

Same idea, for where a vehicle **exits** the zone. Click its two
endpoints.

![All points placed, ready to enter dimensions](images/calibration/08-wizard-review.png)

## Step 5 — Enter the real-world dimensions and save

Enter the two measurements from **Before you start**:

- **World width** — the real-world distance along the P1–P2 (and
  P4–P3) edge, in metres.
- **World height** — the real-world distance along the P1–P4 (far-to-near)
  edge, in metres.

![Dimensions filled in](images/calibration/09-wizard-dims-filled.png)

Click **Compute & Save Calibration**.

![Calibration saved, zone distance and reprojection error shown](images/calibration/10-wizard-saved.png)

You'll see two numbers:

- **Zone distance** — the real-world distance between your entry and exit
  lines, computed from the calibration. Sanity-check this against what
  you'd expect by eye. If it's under 10 metres, the wizard warns you that
  measurement error will be high at that short a distance — you can still
  proceed, but a longer zone gives more accurate speeds.
- **Reprojection error** — how consistent your four quadrilateral points
  are with a flat rectangle. Should be a small fraction of a pixel to a
  few pixels. A large error, or an outright rejection ("image_points must
  form a convex quadrilateral" / "Reprojection error ... px"), means the
  four points aren't actually describing a flat rectangle — re-click them
  more carefully, spread further apart, and in the correct order.

That's it — the camera is calibrated and can be started for speed
estimation.

## Troubleshooting

- **"No camera running" / can't capture a frame** — reference-frame
  capture currently only works for cameras added as a video **file**
  (`source_type: file`). Live RTSP camera calibration isn't supported
  yet.
- **Calibration rejected with a validation error** — the four
  quadrilateral points must be a convex, non-degenerate shape (no
  crossed edges, no three points nearly in a line), entered in the exact
  far-left → far-right → near-right → near-left order above.
- **Points look wrong after zooming or resizing the browser window** —
  reload the page and start the point sequence again; the wizard always
  maps your click back to the frame's original resolution, but a stale
  layout can throw that off mid-sequence.
