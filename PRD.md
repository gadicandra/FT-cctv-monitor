# Product Requirements Document

# Smart CCTV Vehicle Speed Monitor

| Field | Value |
|---|---|
| Version | 2.1 |
| Status | Approved for implementation (M0–M1 scope) |
| Author | Zaky Abdoel |
| Supersedes | v1.0 (Draft, September 2026) |
| Last updated | November 2026 (v2.1: §6.9 helmet violations) |

---

## 0. How to use this document

This PRD is the single source of truth for the project. It is written to be read by both humans and coding agents.

**Rules for any agent or developer implementing this document:**

1. **Work milestone by milestone.** Do not implement a feature from a later milestone because it seems easy. Milestones are gated (Section 19); each has a Definition of Done that must pass before the next begins.
2. **Every functional requirement has an ID (`FR-xx`) and acceptance criteria.** A requirement is not complete until its acceptance criteria are demonstrably met. When you finish work, state which `FR-xx` IDs are now satisfied and how you verified each.
3. **Do not implement anything listed in Section 3 (Non-Goals) or Section 20 (Future Roadmap).** If a task seems to require it, stop and raise it as an open question instead.
4. **Accuracy work is not optional polish.** M3 (accuracy validation) is a hard gate. Do not build the dashboard on top of unvalidated speed numbers.
5. **Never commit credentials, RTSP URLs, or camera snapshots to the repository.** See Section 15.
6. **If this document is ambiguous or wrong, say so.** Do not silently invent a requirement. Add it to Section 21 (Open Questions).

---

## 1. Product overview

Smart CCTV Vehicle Speed Monitor is a computer-vision system that turns an existing fixed CCTV camera into a traffic speed monitoring device. It detects vehicles in the video stream, tracks each vehicle across frames, estimates its speed in km/h using a calibrated ground-plane reference, and presents live monitoring plus historical records through a web dashboard.

The product's value is that it requires **no new hardware at the roadside** — no speed gun, no radar, no inductive loop. It reuses cameras the customer already owns.

**Primary customers:** university campuses, industrial estates and mining sites, private housing complexes, and local government road agencies that want traffic awareness without procuring enforcement-grade equipment.

**What the product is not:** it is not legally certified enforcement equipment. See Section 16.

---

## 2. Problem statement and goals

### 2.1 Problem

Organisations that operate private or semi-private roads have no cheap way to know how fast vehicles actually move on them. Speed guns require an operator to be physically present, cover one point at one time, and produce no data trail. Radar and loop installations cost tens of millions of rupiah per point and require civil works. Meanwhile these organisations often already have CCTV coverage of the exact road segments they care about — the video exists, but nobody can extract speed from it.

### 2.2 Goals

| ID | Goal | How we know we hit it |
|---|---|---|
| G-1 | Extract usable vehicle speed from an existing fixed CCTV camera | Speed MAE ≤ 5 km/h on the validation set (Section 17) |
| G-2 | Make setup achievable by a non-specialist admin | A new camera can be added and calibrated in under 15 minutes following the in-app wizard, with no code changes |
| G-3 | Provide a live operational view | Operator can see annotated video and current vehicle speeds in one screen |
| G-4 | Build a queryable history | Every completed speed measurement is persisted and filterable by camera, time range, vehicle class, and overspeed flag |
| G-5 | Support multi-camera monitoring | 5 concurrent cameras on the reference hardware in Section 10 |

### 2.3 Success metrics

These replace the v1.0 metrics, which were not measurable as written. All targets are measured against the validation protocol in Section 17, not against a general benchmark.

| Metric | Definition | M3 target | Production target |
|---|---|---|---|
| Zone recall | Vehicles that fully traverse the measurement zone and receive exactly one speed record, divided by total such vehicles (counted manually) | ≥ 90% | ≥ 95% |
| ID stability | Vehicles traversing the zone without an ID switch, divided by total | ≥ 90% | ≥ 95% |
| Speed MAE | Mean absolute error vs. GPS ground truth, km/h | ≤ 5.0 | ≤ 3.0 |
| Speed MAPE | Mean absolute percentage error vs. GPS ground truth | ≤ 12% | ≤ 8% |
| Speed bias | Mean signed error — detects systematic calibration error | within ±1.5 km/h | within ±1.0 km/h |
| Data latency | Vehicle exits zone → record visible on dashboard, p95 | ≤ 3 s | ≤ 1.5 s |
| Video latency | Camera glass → browser display, p95, on LAN | ≤ 2 s | ≤ 1 s |
| Processing rate | Effective inference FPS per camera | ≥ 15 | ≥ 20 |

**Note on the v1.0 targets.** "Speed Error ≤ 3 km/h" and "Dashboard latency ≤ 500 ms" were kept as production targets but moved out of MVP. 3 km/h absolute error is roughly 7% at 40 km/h and requires careful homography calibration plus GPS-validated ground truth; it is not reachable with a first-pass two-line implementation. 500 ms glass-to-glass is not reachable with RTSP ingestion plus MJPEG delivery — RTSP buffering alone typically costs 200–500 ms. Sub-second video requires WebRTC (Section 20).

---

## 3. Non-goals

Explicitly out of scope for this product. Do not implement these.

- **License plate recognition / OCR.** Deferred (Section 20). Adds significant privacy and legal obligations.
- **Legal enforcement, ticketing, or fine issuance.** The system produces indicative data only.
- **Identifying drivers or individuals.** No face detection, no person tracking. *Exception (v2.1, §6.9): the helmet module detects riders' heads and tracks each rider on a motorcycle for the few seconds it crosses a portal zone — to decide "helmet or not", never to identify who the rider is. No face recognition, no re-identification across sessions, no plate reading.*
- **Custom model training.** The speed pipeline uses pretrained COCO weights. If accuracy is insufficient, the fix is calibration and camera placement, not fine-tuning — at least until a labelled dataset exists. *Exception (v2.1, §6.9): COCO has no helmet class, so the helmet module uses a custom-trained model (`helm-v1`), trained outside this repository in the SHE project on a labelled dataset of the target portals. This repository still contains no training code; it only loads the weights.*
- **Vehicle counting/classification as a primary product.** Counts are a by-product, not a headline feature.
- **PTZ camera control.** Speed estimation requires a fixed camera. Moving the camera invalidates calibration.
- **Mobile app.** Responsive web only.
- **Multi-tenant SaaS.** Single-organisation deployment.

---

## 4. Users and user stories

| Role | Responsibility | Access |
|---|---|---|
| Admin | Adds cameras, performs calibration, sets speed limits, manages users | Full |
| Operator | Watches live streams, reviews overspeed events | Read + live view |
| Supervisor | Reviews statistics and exports reports | Read-only, no live view required |

### Key user stories

- **US-1 (Admin).** As an admin, I add a camera by entering its RTSP details, and the system tells me within 15 seconds whether it can connect — so I do not have to guess whether the URL is right.
- **US-2 (Admin).** As an admin, I calibrate a camera by clicking four points on a still frame and entering the real-world distances between them, so speed estimates are correct for that specific camera angle.
- **US-3 (Admin).** As an admin, I set a speed limit per camera, because a campus internal road and a perimeter road have different limits.
- **US-4 (Operator).** As an operator, I watch the annotated live view and see each vehicle's ID, class, and speed, so I can spot dangerous driving as it happens.
- **US-5 (Operator).** As an operator, I get a visually distinct alert row when a vehicle exceeds the limit, with a saved snapshot, so I can follow up.
- **US-6 (Supervisor).** As a supervisor, I filter speed records by camera and date range and see average speed, 85th-percentile speed, and overspeed count, so I can report on whether a road is a problem.
- **US-7 (Admin).** As an admin, I am warned if a camera's calibration is missing or stale, so the system never silently reports speeds it cannot trust.

---

## 5. Scope and staging

The v1.0 MVP list (login + multi-camera + RTSP + snapshots + statistics) is a full product, not an MVP. It is restaged here into four increments. Only M0 and M1 are "MVP".

### M0 — Offline pipeline (no web application)

A standalone Python script. Reads a local video file, detects and tracks vehicles, estimates speed, writes an annotated output video and a CSV of speed records. **No FastAPI, no database, no frontend.**

This exists so that accuracy is proven before any UI is built. This is the most commonly skipped step and the most commonly fatal one.

### M1 — Single-camera web application (MVP)

One camera at a time. RTSP or local file source. Calibration wizard. MJPEG live view. SQLite. Overspeed flagging and snapshots. Basic admin login. Recent-records table.

### M2 — Multi-camera and production hardening

Up to 5 concurrent cameras with per-camera worker lifecycle. PostgreSQL. Role-based access (Admin/Operator/Supervisor). Statistics dashboard. Docker Compose deployment. Reconnection and health monitoring.

### M3 — Accuracy and reliability programme

Homography-based continuous speed estimation replacing or augmenting line-crossing. GPS-validated ground truth set. Night and adverse-weather characterisation. Automated regression test on a fixed validation clip.

M3 accuracy work overlaps M0–M2 rather than following it; the milestone table in Section 19 shows the real ordering.

---

## 6. Functional requirements

Each requirement carries an ID, its milestone, and acceptance criteria. Acceptance criteria are the contract — implementation is complete when they pass, not when the code looks finished.

### 6.1 Camera management

**FR-01 — Add camera (M1)**
Admin can register a camera with: name, location description, source type (`rtsp` | `file`), connection details, speed limit in km/h, and direction labels.

*Acceptance:* A camera created via `POST /api/cameras` appears in `GET /api/cameras` with status `unconfigured`. Submitting an invalid source type or a negative speed limit returns HTTP 422 with a field-level error. No RTSP password is ever returned in any API response.

**FR-02 — Test camera connection (M1)**
Before saving, the admin can trigger a connection test that attempts to open the stream and grab one frame.

*Acceptance:* Test returns within 15 seconds with one of `ok` (plus resolution and measured FPS), `auth_failed`, `unreachable`, or `timeout`. A wrong password returns `auth_failed` and not a generic error. The test never blocks other API requests.

**FR-03 — Edit and delete camera (M1)**
*Acceptance:* Editing the source URL or resolution invalidates calibration and sets status back to `unconfigured` (see FR-07). Deleting a camera with existing speed records does not delete the records; it soft-deletes the camera so history stays readable.

**FR-04 — Camera status (M1)**
Each camera exposes a status: `unconfigured`, `calibrated`, `running`, `degraded`, `error`, `stopped`.

*Acceptance:* Status reflects reality within 5 seconds. `degraded` is set when effective FPS drops below 60% of target for more than 10 seconds. Pulling the camera's network cable moves status to `error` within 30 seconds without crashing the process.

### 6.2 Calibration — new in v2.0, absent from v1.0

This section is the highest-risk part of the product. It was missing from v1.0 and no speed feature can be implemented without it.

**FR-05 — Capture reference frame (M1)**
Admin can capture and view a still frame from the live camera to use as the calibration canvas.

*Acceptance:* The captured frame is stored, is the exact resolution the worker will process at, and is redisplayed on later visits to the calibration screen.

**FR-06 — Define ground-plane reference (M1)**
On the reference frame, the admin marks a quadrilateral of four points lying flat on the road surface, and enters the real-world width and length of that quadrilateral in metres. The system computes and stores a homography matrix mapping image pixels to a metric ground plane.

*Acceptance:*
- The four points must form a convex quadrilateral; a self-intersecting or degenerate selection is rejected with a clear message.
- Real-world dimensions must be > 0 and are entered in metres.
- The computed homography is verified by round-tripping the four input points: reprojection error must be under 2 pixels for each point, otherwise the calibration is rejected.
- A sanity check runs on save: transform the quadrilateral's diagonal and confirm the resulting metric length is within 10% of the value implied by the entered width and length.
- The stored calibration records the frame resolution it was created at. Calibration is only valid at that resolution.

**FR-07 — Calibration invalidation (M1)**
*Acceptance:* Changing camera resolution, source URL, or explicitly recalibrating marks the previous calibration `superseded` rather than deleting it. Speed records retain a foreign key to the calibration version used to produce them, so historical numbers remain auditable. A camera with no valid calibration cannot be started for speed estimation — `POST /api/cameras/{id}/start` returns HTTP 409 with reason `calibration_required`.

**FR-08 — Define measurement zone (M1)**
Admin marks the entry line and exit line of the speed measurement zone on the reference frame, and labels the two travel directions.

*Acceptance:* The system computes the real-world distance between the lines from the homography and displays it to the admin for confirmation. If the computed distance is below 10 metres, the UI warns that measurement error will be high (see Section 8.4) but allows the admin to proceed.

### 6.3 Detection and tracking

**FR-09 — Vehicle detection (M0)**
Detect and classify vehicles into car, motorcycle, bus, truck using pretrained COCO weights. All other COCO classes are discarded.

*Acceptance:* On the validation clip, every vehicle that fully traverses the measurement zone in daylight is detected in at least 80% of the frames in which it is unoccluded and inside the zone. Confidence threshold is configurable; the default is documented in the config file with a note on what it trades off.

**FR-10 — Multi-object tracking (M0)**
Assign a persistent integer ID to each detected vehicle, stable across frames.

*Acceptance:* On the validation clip, at least 90% of vehicles traversing the zone keep a single ID from entry line to exit line. ID switch count is reported by the evaluation script, not eyeballed.

**FR-11 — Ground-contact point (M0)**
The tracked reference point for each vehicle is the **bottom-centre of its bounding box**, not the centroid.

*Acceptance:* Documented in code with a comment explaining why (the bottom edge approximates the tyre contact patch, which is the only part of the vehicle on the calibrated ground plane; a centroid sits at a height that varies by vehicle class and introduces class-dependent systematic error). A unit test asserts the reference point calculation.

### 6.4 Speed estimation

**FR-12 — Line-crossing speed estimate (M0)**
When a tracked vehicle's reference point crosses the entry line, record the timestamp. When the same track ID crosses the exit line, record the timestamp and emit `speed = real_world_distance / elapsed_time`, converted to km/h.

*Acceptance:*
- One speed record per vehicle per zone traversal. A vehicle that crosses the entry line, reverses, and crosses again does not produce two records for the same pass.
- A vehicle that crosses the entry line and never reaches the exit line (turned off, occluded until it left, lost track) is discarded after a configurable timeout and produces no record. Silent partial measurements are a defect.
- Direction is derived from crossing order and stored.
- Speeds outside a plausibility window (default 3–150 km/h) are flagged `implausible` and excluded from statistics, but still stored for debugging.

**FR-13 — Timing source correctness (M0)**
This is a correctness requirement, not a performance one.

*Acceptance:*
- For `file` sources, elapsed time is computed from **frame index divided by the file's declared FPS**. Wall-clock time must not be used, because processing runs faster or slower than real time.
- For `rtsp` sources, elapsed time is computed from **wall-clock frame arrival time**, because frames are genuinely dropped and frame counting would understate elapsed time.
- The two code paths are explicit and unit-tested. Mixing them produces speeds wrong by a constant multiple, which is very hard to notice by inspection.

**FR-14 — Homography-based continuous speed (M3)**
Transform the vehicle's ground-contact point to metric coordinates every frame; estimate speed from the smoothed displacement over a sliding window.

*Acceptance:* Produces a speed estimate for a vehicle anywhere in the calibrated region, not only on zone completion. Agrees with the FR-12 line-crossing estimate within 10% on the validation clip. Uses a smoothing window of at least 0.5 s to suppress per-frame jitter.

### 6.5 Overspeed and evidence

**FR-15 — Overspeed flagging (M1)**
A speed record above the camera's configured limit is flagged.

*Acceptance:* Flag is computed at write time using the limit in force at that moment, and the applied limit is stored on the record. Later changes to a camera's speed limit do not retroactively change historical flags.

**FR-16 — Snapshot capture (M1)**
For overspeed events, save a JPEG of the annotated frame.

*Acceptance:* Snapshot is stored outside the repository and outside the web root, served only through an authenticated endpoint. Filename contains no personally identifying information. Storage respects the retention policy in FR-17. If snapshot storage fails, the speed record is still written — evidence capture must never block measurement.

**FR-17 — Data retention (M1)**
*Acceptance:* Retention period for snapshots is configurable, defaults to 30 days, and is enforced by a scheduled cleanup job. Speed records (which contain no imagery) default to 365 days. The configured values are surfaced in the admin UI, not buried in a config file.

### 6.6 Live view and data delivery

**FR-18 — Annotated live stream (M1)**
The dashboard displays the processed video with bounding boxes, track IDs, class labels, speed labels, and the measurement lines drawn on it.

*Acceptance:* Stream renders in a browser with no plugin. Stream delivery uses a latest-frame-wins policy: if the client is slow, it receives the newest available frame and older frames are dropped, never queued. Latency does not grow over a 30-minute session. Closing the browser tab releases server resources within 10 seconds.

**FR-19 — Detection data channel (M1)**
Speed records and current in-zone vehicles reach the frontend on a channel **separate from the video**.

*Acceptance:* Disabling or failing the video stream has no effect on data delivery, and vice versa. Verified by a test that stops the video endpoint and confirms records continue to arrive.

**FR-20 — Records table and filtering (M1)**
*Acceptance:* Table supports filtering by camera, time range, vehicle class, and overspeed flag, and is paginated. A query over 100,000 records returns in under 1 second on the reference hardware.

**FR-21 — Statistics (M2)**
*Acceptance:* Per camera and time range, report vehicle count by class, mean speed, **85th-percentile speed** (the standard traffic-engineering measure, more useful than mean), overspeed count, and overspeed rate. Records flagged `implausible` are excluded and the exclusion count is shown.

### 6.7 Processing control

**FR-22 — Start and stop processing (M1)**
*Acceptance:* `start` is rejected with HTTP 409 if the camera is uncalibrated, already running, or the concurrency limit is reached. `stop` is idempotent. Stopping releases the video capture handle and the worker thread; verified by confirming no growth in thread or file-descriptor count across 20 start/stop cycles.

**FR-23 — Worker isolation (M1)**
CV processing runs in a long-lived worker that owns the video capture and tracker state. It must not run inside an HTTP request handler.

*Acceptance:* No module under `backend/app/api/` imports from `vision/`. Enforced by a test that inspects imports. This boundary is what makes M2 multi-camera and future distributed deployment possible.

**FR-24 — RTSP resilience (M2)**
*Acceptance:* On stream loss, the worker retries with exponential backoff (documented ceiling), logs each attempt without logging credentials, and sets status `error`. On recovery it resumes and resets tracker state, because track IDs cannot be trusted across a gap. It does not emit a speed record spanning the outage.

### 6.8 Authentication

**FR-25 — Admin login (M1)**
*Acceptance:* Passwords stored using a memory-hard hash (Argon2id or bcrypt), never plaintext or unsalted SHA. Sessions expire. There is no default account with a hardcoded password shipped in the repository; first-run setup creates the admin account.

**FR-26 — Role-based authorisation (M2)**
*Acceptance:* Operator cannot reach camera-configuration or calibration endpoints. Supervisor cannot reach live streams or configuration. Authorisation is enforced server-side on every endpoint, not by hiding UI elements. A test asserts each role against each endpoint.


### 6.9 Helmet violations — added in v2.1

A second, independent analytic for **portal cameras** (motorcycle entry/exit
gates with card readers): detect motorcycle riders and passengers without a
helmet. It is a sibling of the speed pipeline, not part of it — its own
worker, its own records table, its own pages — so neither analytic can break
the other.

**Scope notes.** The model (`helm-v1`, YOLO26s, 4 classes `helmet`,
`no_helmet`, `rider`, `motorcycle`) and its zones are produced by the SHE
project (`SHE/deploy/she_helm/`), which owns training, the annotation policy,
and the evaluation. This repository consumes them. Zones are polygons per
lane drawn on a 3840×2160 reference frame — not a homography calibration;
FR-05–FR-08 do not apply. Validation at v2.1: `no_helmet` mAP50 0.849 on 10
boxes from 4 people — an indication, not a measured accuracy. **Shadow mode
only**: every violation is reviewed by a person; nothing is automatically
attributed to anyone (no tap-card correlation yet).

**FR-27 — Helmet camera and zones (v2.1)**
A camera row can be flagged as a helmet camera with a portal (`MSK` | `KEL`).
Its zone polygons come from the SHE zone file for that portal.

*Acceptance:* `start` for a helmet camera fails with HTTP 409 if the source
frame size differs from the zone file's `frame_w × frame_h` — a polygon is
only valid for the frame size and zoom it was drawn on, and a mismatch would
otherwise assign wrong lanes silently.

**FR-28 — Helmet violation detection (v2.1)**
Track motorcycles inside a portal zone; associate each head to its rider and
motorcycle (passengers as separate riders); decide per rider by majority vote
over the rider's track, not per frame.

*Acceptance:* A rider produces at most one violation per track. A rider with
a helmet produces no record at all — compliant riders are never stored.
A passenger without a helmet on a motorcycle whose driver wears one produces
exactly one violation. A pedestrian without a helmet (not associated to a
motorcycle in the zone) produces none. Thresholds (`event_conf`,
`min_frames`, `min_vote_ratio`) live in config, not mid-function.

**FR-29 — Helmet violation evidence (v2.1)**
Each violation stores a head crop, a subject crop, and the full frame, plus
the model version and the vote that produced it.

*Acceptance:* Same storage rules as FR-16 (outside the repository and web
root, served only through an authenticated endpoint, no PII in filenames,
evidence failure never blocks the record). Same retention as FR-17's
snapshot period.

**FR-30 — Helmet records and review (v2.1)**
*Acceptance:* A table filterable by camera, time range, lane and review
status, paginated, with an Excel export and filtered delete matching the
speed records page. A reviewer can mark a violation `confirmed` or
`rejected`; the original detection is never edited.

---

## 7. Camera placement requirements

These are product requirements even though they are physical, because the software cannot compensate for a badly placed camera. They belong in the customer-facing installation guide.

| Requirement | Value | Why |
|---|---|---|
| Camera must be fixed | No PTZ movement, no vibration | Any movement invalidates the homography |
| Mounting height | 5–8 m preferred | Too low and vehicles occlude each other; too high and the ground plane compresses |
| Viewing angle | 15–45° from the road axis | Head-on views give almost no lateral pixel movement to measure; perpendicular views lose the vehicle too fast |
| Measurement zone length | ≥ 15 m, 20–30 m preferred | Shorter zones amplify timing quantisation error (Section 8.4) |
| Zone position in frame | Middle third of the image | Far-field pixels are heavily compressed; near-field suffers lens distortion |
| Frame rate | ≥ 15 FPS delivered by the camera | Below this, timing error dominates |
| Reference measurements | Physically measured with a tape or wheel, or derived from standard road markings | Distances estimated by eye are the single largest source of systematic error |

**Anti-requirement to record explicitly:** a camera looking straight down a road from directly behind traffic cannot be calibrated reliably. If a customer's only camera is mounted this way, the honest answer is that this product will not give them accurate speeds.

---

## 8. Speed estimation design

### 8.1 Why pixels are not metres

A vehicle 20 m from the camera moving 1 m might traverse 40 pixels; the same vehicle 80 m away moving the same 1 m might traverse 6 pixels. Perspective means the pixel-to-metre ratio changes across the frame. Any implementation that assumes a constant scale factor is wrong, and will report speeds that vary with the vehicle's position in the frame.

### 8.2 Method A — line crossing (M0, primary)

Two lines, a known real-world distance apart, and the time between crossings. Simple, robust, easy to debug because the intermediate values are human-inspectable. The main limitations: it produces one number per vehicle per zone rather than a continuous speed, and it assumes constant velocity across the zone, so it reports an average that will understate a vehicle's peak if it decelerates.

**Selected as the primary MVP method.**

### 8.3 Method B — homography / bird's-eye transform (M3)

Warp the image ground plane into metric coordinates, then measure displacement per frame directly. Gives continuous speed and handles acceleration. Requires the same four-point calibration as Method A, so there is no additional setup cost to the customer — it is purely a code upgrade. Sensitive to detection jitter in the ground-contact point, which is why FR-14 mandates smoothing.

**Note:** the calibration data required by Methods A and B is identical (FR-06). Build the calibration once, correctly, and Method B becomes a drop-in improvement rather than a rework.

### 8.4 Timing quantisation — the error budget

Line-crossing timestamps are quantised to the frame interval. At 15 FPS the interval is 67 ms, so each crossing timestamp carries up to ±33 ms of error and the elapsed time carries up to ±67 ms.

| Zone length | Speed | Elapsed time | Worst-case timing error |
|---|---|---|---|
| 10 m | 40 km/h | 0.90 s | 7.4% |
| 20 m | 40 km/h | 1.80 s | 3.7% |
| 20 m | 80 km/h | 0.90 s | 7.4% |
| 30 m | 80 km/h | 1.35 s | 5.0% |

This is why FR-08 warns below 10 m and Section 7 prefers 20–30 m. **Increasing zone length is far cheaper than increasing frame rate**, and this table should drive the installation guidance.

### 8.5 Method C — full intrinsic calibration

Chessboard-based intrinsic calibration corrects lens distortion. It is **not required for the MVP** and is deliberately excluded. It becomes relevant only if a camera uses a wide-angle or fisheye lens where barrel distortion visibly curves straight road markings. In that case, undistort before applying the homography. Record this as a conditional future task, not MVP scope.

---

## 9. Known accuracy limitations

To be stated honestly in customer materials, not discovered by the customer.

| Condition | Expected impact | Mitigation |
|---|---|---|
| Night, unlit road | Detection recall drops sharply; COCO weights are trained mostly on daylight | Characterise in M3, report a separate night accuracy figure, recommend IR illumination |
| Heavy rain | Detection degrades, lens droplets cause false negatives | Characterise; consider a rain-detection quality flag on records |
| Dense traffic / occlusion | ID switches, missed exits, understated counts | BoT-SORT instead of ByteTrack, higher camera mounting |
| Motorcycles | Smallest and fastest-changing class; highest error | Report per-class accuracy separately, never as one blended number |
| Large trucks | Bounding box bottom edge may not be the tyre contact point on a high-clearance vehicle | Accept as a known class-dependent bias; quantify it in M3 |
| Camera bumped or repositioned | Calibration silently invalid, speeds silently wrong | FR-07 invalidation; consider automated drift detection in M3 |

The last row is the most dangerous failure mode in the whole product: it produces confident, plausible-looking, wrong numbers with no error message.

---

## 10. Non-functional requirements

The v1.0 NFRs ("5 kamera, 1080p, 500 ms") are kept as production targets but restated with the hardware they require, because they were silently assuming a GPU.

### 10.1 Performance and capacity

| Requirement | M1 | M2 / Production |
|---|---|---|
| Concurrent cameras | 1 | 5 |
| Ingest resolution | up to 1080p | up to 1080p |
| Inference resolution | 640 px (downscaled) | 640 px |
| Effective FPS per camera | ≥ 15 | ≥ 20 |
| Data latency (p95) | ≤ 3 s | ≤ 1.5 s |
| Video latency (p95, LAN) | ≤ 2 s | ≤ 1 s |

**Note:** ingest at 1080p, infer at 640. Running YOLO at native 1080p costs roughly 3× the compute for negligible accuracy gain on vehicle-sized objects. Detections are scaled back to source coordinates for annotation and calibration.

### 10.2 Reference hardware

| Deployment | Spec | Realistic capability |
|---|---|---|
| M0/M1 development | Laptop, modern 8-core CPU, no GPU | 1 camera at 8–12 FPS with `yolo11n`. Adequate for development; borderline for the ≥15 FPS requirement. |
| M1 acceptance | Any machine with NVIDIA GPU ≥ 6 GB VRAM | 1 camera comfortably above 20 FPS |
| M2 production | Ubuntu 22.04/24.04, 8+ cores, 32 GB RAM, NVIDIA GPU 12 GB VRAM (RTX 3060 / A2000 / T4 class) | 5 cameras at 20 FPS with `yolo11s` |

**This is a firm conclusion, not a preference: 5 concurrent 1080p cameras is a GPU requirement.** Do not plan a CPU-only production deployment against the G-5 goal. If the customer cannot supply a GPU, reduce camera count or accept frame skipping and the resulting accuracy loss — and say so in the proposal.

### 10.3 Other

- **Platform:** Ubuntu Linux 22.04 LTS or 24.04 LTS, Python 3.11 or 3.12. Avoid 3.13 until CV wheel support matures.
- **Availability:** best-effort. No HA requirement. Worker crash must not take down the API.
- **Observability:** structured logs, per-camera FPS and latency metrics, and a health endpoint. Logs must never contain credentials (FR-24, Section 15).
- **Storage:** snapshot growth must be estimated and documented before M2 deployment. At roughly 200 KB per snapshot, 200 overspeed events per day per camera across 5 cameras is about 200 MB/day, or 6 GB/month before retention cleanup.

---

## 11. System architecture

### 11.1 Correction to v1.0

v1.0 described the architecture as:

```
CCTV (RTSP) → FastAPI + YOLOv11 + ByteTrack → PostgreSQL → Next.js
```

Collapsing FastAPI and the CV pipeline into one box hides the most important structural decision in the system. An HTTP request lives for milliseconds and is stateless; a tracker holds per-vehicle memory across thousands of frames and must live for hours. If detection runs inside a request handler, the request blocks, the API becomes unresponsive, and tracker state is destroyed between calls.

### 11.2 Corrected architecture

```
  ┌─────────────────────┐
  │  Video source       │   RTSP camera or local file
  └──────────┬──────────┘
             │  (backend connects directly; never via the browser)
             ▼
  ┌─────────────────────────────────────────────┐
  │  CV worker  (one long-lived worker/camera)  │
  │  ─────────────────────────────────────────  │
  │  decode → detect → track → transform →      │
  │  zone logic → speed → annotate              │
  │  owns: capture handle, tracker state,        │
  │         per-track crossing timestamps        │
  └──────┬──────────────────────────────┬───────┘
         │                              │
         ▼                              ▼
  ┌──────────────────┐        ┌────────────────────┐
  │ Annotated frame  │        │  Database          │
  │ buffer           │        │  speed records,    │
  │ latest only,     │        │  live in-zone      │
  │ in memory        │        │  state             │
  └────────┬─────────┘        └─────────┬──────────┘
           │                            │
           ▼                            ▼
  ┌─────────────────────────────────────────────┐
  │  FastAPI backend                            │
  │  control endpoints  │ data endpoints        │
  │  stream endpoint    │ auth                  │
  │  never imports vision/  (FR-23)             │
  └──────────────────┬──────────────────────────┘
                     │
       ┌─────────────┴─────────────┐
       ▼                           ▼
  video channel               data channel
  MJPEG (M1)                  REST poll (M1)
  WebRTC (future)             WebSocket (M2)
       │                           │
       └─────────────┬─────────────┘
                     ▼
       ┌───────────────────────────┐
       │  Web dashboard            │
       └───────────────────────────┘
```

### 11.3 Four distinct artefacts — keep these separate in your head and in the code

| Artefact | What it is | Where it may travel |
|---|---|---|
| Raw CCTV stream | H.264 over RTSP, compressed, unplayable in browsers | Camera → worker only. Never leaves the backend network. |
| CV pipeline data | Numpy arrays, detection objects, tracker state. Not video at all. | Inside the worker process only. |
| Processed video stream | A *new* video the backend generates: frames with annotations drawn, re-encoded as JPEG | Worker → API → browser. Optional; the system works without it. |
| Detection data | JSON: `{track_id, class, speed_kmh, direction, timestamp, overspeed}` | Worker → database → API → browser, on its own channel. |

Keeping the last two on separate channels (FR-19) is the highest-leverage structural decision in the design. It means video can lag, drop, or be switched off entirely without affecting the speed data, and it means the data is queryable, exportable, and testable while pixels are none of those things.

### 11.4 Deployment topology

| Stage | Topology | Rationale |
|---|---|---|
| M0 | Single script | No services needed |
| M1 | Single process — worker as a thread inside the FastAPI app, shared frame behind a lock | Simplest thing that respects the FR-23 boundary |
| M2 | Single host, Docker Compose — API container, worker container(s), Postgres, Redis as the worker↔API bus | Worker crash isolation; per-camera scaling |
| Future | Separate GPU inference host; API and frontend on cheap CPU tier | Only the CV workload needs a GPU; do not pay GPU rates for the web tier |
| Future | Edge device (Jetson-class) at the camera, streaming records not video | Justified by bandwidth cost or data-residency rules, not by default |

The M1→M2→future path is mechanical *only if* FR-23 holds from day one. Violating that boundary early is the cheapest mistake to make and the most expensive to undo.

---

## 12. Data model

### 12.1 M1 schema (SQLite)

**`users`** — `id` PK, `username` UNIQUE, `password_hash`, `role`, `created_at`, `last_login_at`.

**`cameras`** — `id` PK, `name`, `location`, `source_type`, `source_url`, `credential_ref` (a reference to a secret, not the secret), `speed_limit_kmh`, `direction_a_label`, `direction_b_label`, `status`, `is_deleted`, `created_at`, `updated_at`.
*Why:* the configuration entity everything else hangs off. `credential_ref` exists so that passwords live in the secret store, never in the row (Section 15).

**`calibrations`** — `id` PK, `camera_id` FK, `version`, `frame_width`, `frame_height`, `image_points` (JSON, 4 points), `world_width_m`, `world_height_m`, `homography_matrix` (JSON, 3×3), `entry_line` (JSON), `exit_line` (JSON), `zone_distance_m`, `reprojection_error_px`, `reference_frame_path`, `is_active`, `created_at`, `created_by`.
*Why:* **this table did not exist in v1.0 and is the table the product depends on.** Versioned rather than mutated so that historical speed records stay auditable — you can always answer "what calibration produced this number?".

**`processing_sessions`** — `id` PK, `camera_id` FK, `calibration_id` FK, `started_at`, `stopped_at`, `stop_reason`, `frames_processed`, `avg_fps`, `dropped_frames`.
*Why:* the unit of "a run". Gives you per-run performance data and a place to attribute records, which makes debugging "why were speeds wrong last Tuesday" tractable.

**`speed_records`** — `id` PK, `camera_id` FK, `session_id` FK, `calibration_id` FK, `track_id`, `vehicle_class`, `detection_confidence`, `speed_kmh`, `direction`, `entry_timestamp`, `exit_timestamp`, `elapsed_seconds`, `zone_distance_m`, `applied_speed_limit_kmh`, `is_overspeed`, `quality_flag`, `snapshot_path`, `created_at`.
*Why:* the product's actual output. Note `zone_distance_m` and `applied_speed_limit_kmh` are **denormalised onto the record deliberately** — they capture the values in force at measurement time, so later config changes cannot retroactively alter history (FR-15).
*Note:* `track_id` is only unique within a session, never globally. Do not treat it as a vehicle identity across runs.

`quality_flag` values: `ok`, `implausible_speed`, `short_track`, `low_confidence`, `partial_occlusion`.

### 12.2 ERD summary

```
users ──────< processing_sessions (created_by, optional)

cameras ─┬──< calibrations        (one active, many superseded)
         ├──< processing_sessions
         └──< speed_records

calibrations ─┬──< processing_sessions
              └──< speed_records

processing_sessions ──< speed_records
```

All relationships are one-to-many left to right. `speed_records` carries three foreign keys so that any record can be traced back to the exact camera configuration, calibration version, and run that produced it.

### 12.3 Evolution to production

- SQLite → PostgreSQL via SQLAlchemy; a connection-string change if no raw SQL was written. **Write no raw SQL in M1** for this reason.
- Add indexes on `speed_records (camera_id, entry_timestamp)` and `(is_overspeed, entry_timestamp)` before the table exceeds ~100k rows.
- If per-frame trajectory data is ever stored, put it in a separate table with TimescaleDB, not in `speed_records`.
- Add `vehicle_detections` (per-frame boxes) only if a concrete need appears. It grows at roughly 15 rows per vehicle-second and is almost never queried. Deliberately excluded from M1.

---

## 13. API design

Base path `/api`. All endpoints require authentication except `POST /api/auth/login` and `GET /api/health`.

### 13.1 Endpoint summary

| Method | Path | Purpose | Milestone |
|---|---|---|---|
| POST | `/auth/login` | Obtain a session | M1 |
| POST | `/auth/logout` | End session | M1 |
| GET | `/cameras` | List cameras with status | M1 |
| POST | `/cameras` | Register a camera | M1 |
| GET | `/cameras/{id}` | Camera detail | M1 |
| PATCH | `/cameras/{id}` | Update camera | M1 |
| DELETE | `/cameras/{id}` | Soft-delete camera | M1 |
| POST | `/cameras/{id}/test-connection` | Probe the stream | M1 |
| GET | `/cameras/{id}/reference-frame` | Capture/fetch calibration still | M1 |
| POST | `/cameras/{id}/calibration` | Create a calibration version | M1 |
| GET | `/cameras/{id}/calibration` | Active calibration | M1 |
| POST | `/cameras/{id}/start` | Start processing | M1 |
| POST | `/cameras/{id}/stop` | Stop processing | M1 |
| GET | `/cameras/{id}/status` | Live status and FPS | M1 |
| GET | `/cameras/{id}/stream` | MJPEG annotated video | M1 |
| GET | `/cameras/{id}/live-vehicles` | Vehicles currently in zone | M1 |
| GET | `/speed-records` | Filtered, paginated records | M1 |
| GET | `/speed-records/{id}/snapshot` | Authenticated snapshot | M1 |
| GET | `/statistics` | Aggregates | M2 |
| WS | `/ws/cameras/{id}` | Live record push | M2 |
| GET | `/health` | Liveness and per-worker health | M1 |

### 13.2 Representative contracts

**`POST /api/cameras`**

```json
{
  "name": "North Gate Inbound",
  "location": "Main campus north entrance",
  "source_type": "rtsp",
  "source_url": "rtsp://<CAMERA_HOST>:554/stream1",
  "credential_ref": "CAM_NORTH_GATE",
  "speed_limit_kmh": 30,
  "direction_a_label": "inbound",
  "direction_b_label": "outbound"
}
```

Response `201`:

```json
{
  "id": 1,
  "name": "North Gate Inbound",
  "source_type": "rtsp",
  "source_host": "<CAMERA_HOST>",
  "speed_limit_kmh": 30,
  "status": "unconfigured",
  "calibration": null,
  "created_at": "2026-09-03T08:14:22Z"
}
```

Note what is absent: no `source_url` with credentials, no `credential_ref` value echoed back. Only the host is returned, for display.

*Validation:* `name` 1–100 chars, unique among non-deleted cameras. `source_type` in `{rtsp, file}`. `speed_limit_kmh` integer 5–150. For `source_type: file`, path must resolve inside a configured allowlisted directory — **an arbitrary filesystem path is a path-traversal vulnerability**.
*Errors:* `422` validation, `409` duplicate name, `401` unauthenticated, `403` non-admin.

**`POST /api/cameras/{id}/calibration`**

```json
{
  "frame_width": 1920,
  "frame_height": 1080,
  "image_points": [[642, 588], [1284, 592], [1512, 918], [398, 910]],
  "world_width_m": 7.0,
  "world_height_m": 22.5,
  "entry_line": [[620, 600], [1300, 604]],
  "exit_line": [[390, 900], [1520, 906]]
}
```

Response `201`:

```json
{
  "id": 3,
  "camera_id": 1,
  "version": 2,
  "zone_distance_m": 22.5,
  "reprojection_error_px": 0.61,
  "is_active": true,
  "warnings": [],
  "created_at": "2026-09-03T08:31:07Z"
}
```

Response `422` on a bad quadrilateral:

```json
{
  "detail": [{
    "loc": ["body", "image_points"],
    "msg": "Points do not form a convex quadrilateral. Order them clockwise starting from the far-left point on the road surface.",
    "type": "value_error.geometry"
  }]
}
```

The error message tells the admin how to fix it. Generic validation messages are a defect on this endpoint specifically, because non-technical admins will hit it.

**`POST /api/cameras/{id}/start`**

Response `409`:

```json
{
  "detail": {
    "reason": "calibration_required",
    "message": "This camera has no active calibration. Speed estimation cannot run without it.",
    "next_step": "POST /api/cameras/1/calibration"
  }
}
```

Other `409` reasons: `already_running`, `concurrency_limit_reached`, `source_unreachable`.

**`GET /api/speed-records`**

Query: `camera_id`, `from`, `to`, `vehicle_class`, `overspeed_only`, `quality`, `page`, `page_size` (default 50, max 200).

```json
{
  "items": [{
    "id": 8842,
    "camera_id": 1,
    "camera_name": "North Gate Inbound",
    "track_id": 47,
    "vehicle_class": "car",
    "speed_kmh": 42.6,
    "direction": "inbound",
    "applied_speed_limit_kmh": 30,
    "is_overspeed": true,
    "quality_flag": "ok",
    "entry_timestamp": "2026-09-03T09:12:04.220Z",
    "exit_timestamp": "2026-09-03T09:12:05.980Z",
    "elapsed_seconds": 1.76,
    "zone_distance_m": 22.5,
    "has_snapshot": true
  }],
  "page": 1,
  "page_size": 50,
  "total": 1284,
  "excluded_implausible": 7
}
```

`has_snapshot` is a boolean, not a path — the client requests the image through the authenticated endpoint. Never return a directly fetchable file path.

---

## 14. Frontend design

### 14.1 Stack

- **M1:** Next.js + TailwindCSS as specified in v1.0 is fine, but the live view must be a plain `<img src="/api/cameras/1/stream">`. Do not reach for a video library for MJPEG. Records table polls on an interval.
- **M2:** replace polling with the WebSocket channel. Add role-aware navigation.

### 14.2 Screens

**Login** — minimal.

**Camera list** — table of cameras with status badge, current FPS, and start/stop control. A camera with status `unconfigured` shows a prominent "Calibrate" call to action rather than a disabled start button, so the required next step is obvious.

**Add/edit camera** — form, with "Test connection" giving inline feedback before save. The password field is write-only: it never displays an existing value, and shows "unchanged" rather than a masked placeholder.

**Calibration wizard** — the highest-value screen and the one most likely to be under-designed. Four steps:
1. Capture reference frame.
2. Click four road-surface points on the frame; the app draws the quadrilateral live and rejects non-convex selections immediately, before submission.
3. Enter real-world width and length in metres, with a short explainer on measuring from lane markings.
4. Draw the entry and exit lines; the app displays the computed real-world zone distance for confirmation and warns if it is under 10 m.

Design note: overlay the computed metric grid back onto the reference frame at step 4. If the grid looks skewed relative to the road, the calibration is wrong, and the admin can see it immediately. This single visual check catches most calibration errors before any speed is ever recorded.

**Live monitoring** — annotated stream, a panel of vehicles currently in the zone, a live-updating recent-records list, and a visible per-camera FPS and status indicator. If status is `degraded`, say so on this screen; a silently slow pipeline produces silently wrong speeds.

**Records** — filterable, paginated table; row click opens the snapshot for overspeed events.

**Statistics (M2)** — count by class, mean and 85th-percentile speed, overspeed rate, over a selected range.

### 14.3 UI honesty requirements

These are requirements, not suggestions, because the product reports numbers people may act on.

- A camera without valid calibration must never display a speed.
- `implausible` records must be visually distinguished, not silently shown as fact.
- Displayed speeds are rounded to whole km/h. One decimal place implies a precision the system does not have.
- Every screen showing speed data carries a short indicative-measurement notice (Section 16).

---

## 15. Security and privacy

### 15.1 Credential handling

- RTSP credentials never appear in frontend code, API responses, URLs, query strings, logs, error messages, or the repository.
- Credentials live in environment variables (M1) or a secret store (M2). The `cameras` row stores only `credential_ref`, a lookup key.
- The worker resolves the credential at connection time and constructs the RTSP URL in memory.
- Logging must scrub credentials. A log line that prints a full RTSP URL on connection failure is a defect — this is the single most common way these systems leak.
- The frontend sends a camera's *identifier* to request a stream. It never sends or receives a stream URL.

### 15.2 Application security

- HTTPS in any non-local deployment; camera credentials over plain HTTP is a hard no.
- Argon2id or bcrypt for passwords; no default shipped account (FR-25).
- Server-side authorisation on every endpoint (FR-26). Hiding a button is not authorisation.
- All input validated with Pydantic. File-source paths restricted to an allowlisted directory.
- Snapshots stored outside the web root, served only through the authenticated endpoint.
- Rate-limit the login endpoint.
- Cameras should sit on a network segment not routable from the internet. The backend reaches them; nothing else does.

### 15.3 Privacy

The system records imagery of vehicles on a road, which in Indonesia falls under UU No. 27/2022 (Pelindungan Data Pribadi) once it becomes linkable to an individual — and a snapshot showing a legible plate is linkable.

- Purpose limitation: snapshots exist for overspeed review only.
- Retention: default 30 days, enforced by a job, configurable and surfaced in the UI (FR-17).
- Access logging: record who viewed which snapshot.
- Signage: the customer must post notice that the area is monitored. Include this in the deployment checklist.
- **If plate OCR is ever added (Section 20), a formal privacy assessment is a prerequisite, not a follow-up.** The current no-OCR scope is what keeps the privacy burden manageable, and that is a reason to keep it out of scope, not just a sequencing choice.

---

## 16. Legal and accuracy disclaimer

To appear in the product UI, documentation, and any customer proposal:

> This system provides **indicative** speed measurements derived from video analysis. It is not type-approved or legally calibrated enforcement equipment. Its output must not be used as the sole basis for issuing fines, disciplinary action, or any legal proceeding. Accuracy depends on camera placement, calibration quality, lighting, and weather, and degrades measurably at night and in heavy rain.

Reason this matters commercially as well as ethically: a customer who believes they have bought enforcement equipment will discover otherwise at the worst possible moment. Setting the expectation up front is what makes the product defensible.

---

## 17. Accuracy evaluation protocol

Accuracy claims require a fixed, reproducible measurement. This section defines it.

### 17.1 Ground truth

**Preferred method — GPS-logged test drives.** Drive a vehicle through the measurement zone at controlled speeds (20, 30, 40, 50, 60 km/h), recording GPS speed at ≥ 1 Hz. Minimum 25 passes across the speed range, both directions, including at least 3 motorcycle passes. Sync GPS log to video via a visible timestamp or a clap/flash marker at the start of recording.

**Fallback — two-observer stopwatch** over a long, physically measured baseline. Higher uncertainty; state it when reporting.

Record the ground-truth set once, keep the video clip in version control (or object storage with a pinned reference), and treat it as a **regression test fixture**. Every change to detection, tracking, or speed code reruns it.

### 17.2 Metrics

Let `n` be the number of matched passes, `y` truth, `ŷ` predicted.

- **MAE** = mean(|ŷ − y|). Report in km/h. Primary headline metric — directly interpretable.
- **MAPE** = mean(|ŷ − y| / y) × 100. Primary for cross-speed comparison, since a 4 km/h error means something different at 20 than at 80.
- **RMSE** = sqrt(mean((ŷ − y)²)). Secondary. Penalises large errors, so it surfaces occasional catastrophic misreads that MAE hides.
- **Bias** = mean(ŷ − y). **Do not skip this one.** A consistent bias means a systematic error — nearly always a wrong distance measurement or a wrong FPS assumption — and it is fixable with one number. Scattered error with near-zero bias means noise, which is a different problem. MAE alone cannot tell these apart, which is why bias is a required metric here.

### 17.3 Recommendation

**MAPE as the primary target, with bias as the diagnostic.** Report MAE alongside because customers think in km/h. Break every figure down by vehicle class and by lighting condition; a single blended accuracy number is close to meaningless for this product.

### 17.4 Reporting format

Every accuracy report states: metric values, `n`, ground-truth method, camera and calibration version, clip identifier, lighting and weather, and per-class breakdown. An accuracy figure without these is not a result.

---

## 18. Project structure

Refines the flat v1.0 layout. The key change is separating `vision/` from `backend/` — this is the FR-23 boundary made physical, and it is what makes the M2 and distributed deployments possible.

```
smart-cctv-speed-monitor/
│
├── README.md
├── PRD.md                          # this document
├── .env.example                    # no real values, ever
├── docker-compose.yml
├── pyproject.toml
│
├── backend/
│   └── app/
│       ├── main.py                 # FastAPI app factory
│       ├── api/                    # routers only; thin. MUST NOT import vision/
│       │   ├── auth.py
│       │   ├── cameras.py
│       │   ├── calibration.py
│       │   ├── streams.py
│       │   ├── records.py
│       │   └── statistics.py
│       ├── services/               # orchestration; owns worker lifecycle
│       │   ├── worker_manager.py   # start/stop/status; the API↔vision bridge
│       │   ├── frame_buffer.py     # latest-frame-wins store
│       │   └── credentials.py      # secret resolution; the only place
│       ├── schemas/                # Pydantic request/response models
│       ├── db/
│       │   ├── models.py           # SQLAlchemy ORM
│       │   ├── session.py
│       │   └── migrations/         # Alembic
│       └── core/
│           ├── config.py           # settings from env
│           ├── security.py         # hashing, sessions
│           └── logging.py          # includes credential scrubbing
│
├── vision/                         # pure CV. No FastAPI, no HTTP, no ORM.
│   ├── pipeline.py                 # the worker loop; the heart of the system
│   ├── detection/
│   │   └── detector.py             # YOLO wrapper, class filtering
│   ├── tracking/
│   │   └── tracker.py              # ByteTrack/BoT-SORT wrapper
│   ├── calibration/
│   │   ├── homography.py           # matrix computation, validation
│   │   └── zones.py                # line/zone geometry
│   ├── speed/
│   │   ├── line_crossing.py        # Method A (FR-12)
│   │   ├── continuous.py           # Method B (FR-14)
│   │   └── timing.py               # file vs RTSP time sources (FR-13)
│   ├── video/
│   │   ├── capture.py              # source abstraction, reconnection
│   │   └── annotate.py             # drawing
│   └── config.py                   # thresholds, model paths
│
├── frontend/                       # Next.js
│   └── src/
│       ├── app/
│       ├── components/
│       │   └── calibration/        # the wizard; most complex component
│       └── lib/api.ts              # single API client
│
├── models/                         # weights. gitignored.
├── data/
│   ├── validation/                 # ground-truth clips + GPS logs
│   ├── reference_frames/           # gitignored
│   └── snapshots/                  # gitignored. never in web root.
│
├── scripts/
│   ├── run_offline.py              # M0 entry point
│   └── evaluate_accuracy.py        # Section 17 protocol
│
├── tests/
│   ├── unit/                       # geometry, timing, speed math
│   ├── integration/                # API contracts
│   ├── accuracy/                   # regression against validation clip
│   └── test_boundaries.py          # asserts api/ does not import vision/
│
└── docs/
    ├── installation.md
    ├── camera_placement.md         # Section 7, customer-facing
    ├── calibration_guide.md
    └── accuracy_report.md          # living document
```

**Directory responsibilities in one line each:**

`backend/app/api` — HTTP surface, nothing else. `backend/app/services` — the only place that knows both HTTP and vision exist. `vision/` — importable and testable with zero web dependencies; you should be able to `python -m vision.pipeline` on a file. `frontend/` — presentation. `scripts/` — operator and developer entry points. `tests/accuracy` — the thing that stops accuracy silently regressing.

---

## 19. Technology stack

Confirms most of v1.0 with reasoning and one licensing warning.

| Layer | M1 | M2 / Production | Note |
|---|---|---|---|
| Language | Python 3.11/3.12 | same | |
| Detection | Ultralytics `yolo11n.pt` | `yolo11s.pt`, TensorRT-exported | COCO already contains all four vehicle classes; no training needed |
| Tracking | ByteTrack | ByteTrack, BoT-SORT if occlusion hurts | Motion/IoU based, no appearance model, fast — well suited to predictable road traffic |
| CV utilities | Supervision (Roboflow) | same | Good call in v1.0. Provides `LineZone`, `PolygonZone`, `ViewTransformer`, and annotators — removes a lot of hand-rolled geometry |
| Frames | OpenCV | same | |
| Backend | FastAPI | same | Async streaming responses, Pydantic validation, and `/docs` is genuinely useful during M1 |
| Database | SQLite + SQLAlchemy | PostgreSQL | SQLAlchemy makes the switch a connection string; write no raw SQL |
| Worker bus | in-process | Redis | |
| Frontend | Next.js + Tailwind | same | |
| Video out | MJPEG | WebRTC via MediaMTX | MJPEG is ~10 lines and needs no client library; high bandwidth, few viewers. Correct for M1, wrong for scale |
| Deployment | bare metal | Docker Compose | |

### 19.1 Licensing — resolve before any commercial deployment

**Ultralytics YOLO (v8/v11) is AGPL-3.0.** For a product that will be deployed to paying institutional customers, AGPL is a real constraint: the network-use clause can require making your source available to users of the service. The options are a commercial Ultralytics licence, or an Apache/MIT-licensed alternative such as RT-DETR or a YOLOX/YOLOv5-era permissive variant.

This is not a blocker for M0–M2 internal development. It is a blocker for the first paid deployment. It belongs in the risk register (Section 21) and needs a decision before commercial launch, not after.

---

## 20. Milestones

| # | Milestone | Goal | Definition of Done |
|---|---|---|---|
| **M0.1** | Environment | Runnable CV stack | `yolo11n` loads, OpenCV reads a video file, versions pinned in `pyproject.toml` |
| **M0.2** | Detection | Boxes on a video (FR-09) | Output `.mp4` with class + confidence labels for the four vehicle classes only. Visual review passes. |
| **M0.3** | Tracking | Stable IDs (FR-10, FR-11) | Pick one vehicle, follow its ID entry to exit; no switch. Ground-contact point unit test passes. **Hard gate — do not proceed on unstable IDs.** |
| **M0.4** | Calibration + speed | First numbers (FR-06, FR-08, FR-12, FR-13) | `run_offline.py` writes a CSV of speed records. Numbers are plausible. Timing-source unit tests pass. |
| **M0.5** | Accuracy v1 | Validated numbers (Section 17) | Ground-truth set recorded. `evaluate_accuracy.py` reports MAE ≤ 5 km/h, MAPE ≤ 12%, bias within ±1.5. **Hard gate — no web work until this passes.** |
| **M1.1** | Worker + API | Controllable pipeline (FR-22, FR-23) | Start/stop from `/docs`. `test_boundaries.py` passes. 20 start/stop cycles leak no threads or file descriptors. |
| **M1.2** | Persistence | Records stored (Section 12) | Alembic migrations run clean. Records queryable with filters. Calibration versioning works. |
| **M1.3** | Calibration API + wizard | Admin can calibrate (FR-05–FR-08) | A person who has not seen the code calibrates a camera in under 15 minutes using only `docs/calibration_guide.md`. |
| **M1.4** | Live view + dashboard | Operator screen (FR-18–FR-20) | Annotated stream renders; latency does not grow over 30 minutes; stopping the video endpoint does not stop data (FR-19 test). |
| **M1.5** | Auth, overspeed, snapshots | MVP complete (FR-15, FR-16, FR-25) | No hardcoded credentials anywhere. Snapshot endpoint rejects unauthenticated requests. Retention job runs. |
| **M1.6** | RTSP integration | Real camera (FR-02, FR-24) | Unplug the camera's network cable: status goes `error`, process survives, recovery works, no credential appears in any log line. |
| **M2.1** | Multi-camera | 5 concurrent (G-5) | 5 cameras at ≥ 20 FPS each on reference hardware. One worker crash does not affect the others. |
| **M2.2** | Postgres + roles | Production data layer (FR-26) | Migration from SQLite verified. Role matrix test passes for every endpoint. |
| **M2.3** | Statistics | Supervisor view (FR-21) | 85th-percentile calculation verified against a hand-computed sample. |
| **M2.4** | Deployment | Reproducible install | `docker compose up` works on a clean Ubuntu host from `docs/installation.md` alone. |
| **M3.1** | Homography speed | Continuous estimation (FR-14) | Agrees with line-crossing within 10% on the validation clip. |
| **M3.2** | Accuracy v2 | Production targets | MAE ≤ 3 km/h, MAPE ≤ 8%. Per-class and night figures reported separately in `docs/accuracy_report.md`. |
| **M3.3** | Regression harness | Accuracy cannot silently regress | Accuracy suite runs in CI against the pinned validation clip and fails the build on regression. |

### Future roadmap (not scope — do not implement)

Plate OCR (privacy assessment required first), traffic heatmap, Telegram/WhatsApp alerting, PDF report export, multi-site aggregation, automated calibration drift detection, WebRTC delivery, edge deployment.

---

## 21. Risks

| Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|
| Camera moves; calibration silently invalid | **Critical** — confident wrong numbers, no error | High over months | FR-07 invalidation; periodic reference-frame comparison; drift detection in M3 |
| Distance measurement error | Systematic speed bias | High | Physical tape measurement mandatory; bias metric in Section 17 catches it |
| 5 cameras attempted on CPU | NFRs unmeetable, project appears failed | Medium | Section 10.2 states the GPU requirement plainly; verify hardware before committing to G-5 |
| Ultralytics AGPL licence | Blocks commercial launch | **Certain if unaddressed** | Decide before first paid deployment (Section 19.1) |
| Night accuracy far below daytime | Customer expectation breach | High | Characterise and report separately (Section 9); never quote a single blended figure |
| Web UI built before accuracy validated | Weeks debugging streaming while numbers are wrong | High without discipline | M0.5 is a hard gate |
| Credentials leaked via logs | Camera network compromise | Medium | Scrubbing in `core/logging.py`; explicit test |
| Product used as enforcement evidence | Legal exposure | Medium | Section 16 disclaimer in UI and contract |
| Motorcycle accuracy poor | Unusable in Indonesian traffic mix | **High** — motorcycles dominate local traffic | Per-class metrics from M0.5; treat as a first-class accuracy target, not an edge case |

---

## 22. Open questions

Resolve these before the milestone noted.

1. **Which camera hardware will the first deployment use?** Needed before M1.6 — vendor RTSP path formats vary considerably.
2. **Is a GPU available for the first production deployment?** Needed before committing to G-5. If not, revise the camera count in Section 10.1.
3. **Can a GPS-logged test drive be arranged on the target road?** Needed before M0.5. If not, the fallback method and its higher uncertainty must be accepted in writing.
4. **What is the actual speed limit and expected speed range on the target roads?** Affects zone length design (Section 8.4).
5. **Licence path for Ultralytics?** Needed before commercial launch.
6. **Does the customer have any existing enforcement process this feeds into?** Affects how strongly Section 16 must be foregrounded.
7. **Which road markings are available for distance reference at the target site?** Affects calibration guide content.

---

## 23. Changes from v1.0

| Area | Change |
|---|---|
| Calibration | **Added as a full feature area** (FR-05–FR-08, `calibrations` table, wizard, API). Absent from v1.0; the product cannot exist without it. |
| Success metrics | Rewritten as measurable definitions with a stated evaluation protocol. Added bias. `≤3 km/h` and `500 ms` moved from MVP to production targets with reasoning. |
| Architecture | Corrected the single-box `FastAPI + YOLO` into a worker/API split with a codified import boundary (FR-23). Separated video and data channels (FR-19). |
| NFRs | Stated the GPU requirement behind "5 cameras 1080p". Separated ingest from inference resolution. Split video and data latency. |
| Scope | v1.0's MVP restaged into M0–M3 with M0 (offline, no web) added and M0.5 accuracy as a hard gate. |
| Requirements | Every functional requirement given an ID and acceptance criteria. |
| Data model | Added `calibrations` and `processing_sessions`; added deliberate denormalisation for historical integrity; documented `track_id` scoping. |
| Security | Expanded to credential architecture, path-traversal on file sources, log scrubbing, snapshot access control. |
| Privacy | Added — UU PDP considerations, retention, access logging, signage. |
| Legal | Added indicative-measurement disclaimer. |
| Camera placement | Added as a requirement section with an explicit anti-requirement. |
| Limitations | Added a known-limitations table including the silent-calibration-drift failure mode. |
| Licensing | Added the Ultralytics AGPL warning. |
| Structure | Separated `vision/` from `backend/`; added `tests/accuracy` and boundary test. |
| Motorcycles | Promoted from implicit to a named accuracy risk, given the local traffic mix. |
| **v2.1 — Helmet violations** | Added §6.9 (FR-27–FR-30): a second analytic for portal cameras, using a custom model produced by the SHE project. Two narrow, written exceptions to §3 (custom weights; per-rider tracking within a zone). Shadow mode only. |

---

## 24. Glossary

**Bounding box** — the rectangle a detector draws around an object, given as pixel coordinates.
**Track ID** — an integer a tracker assigns to keep the same object identifiable across frames. Unique within a session only.
**ID switch** — when a tracker loses an object and reassigns it a new ID, or swaps two objects' IDs. Breaks speed measurement.
**Ground-contact point** — the bottom-centre of a bounding box, used as the vehicle's position because it approximates where the tyres meet the road.
**Homography** — a 3×3 matrix mapping points on one plane to another; here, image pixels to real-world metres on the road surface.
**Ground plane** — the flat road surface the calibration is defined against. Only points on it can be measured accurately.
**Measurement zone** — the region between the entry and exit lines where speed is calculated.
**MAE / MAPE / RMSE / bias** — error metrics; see Section 17.2.
**85th-percentile speed** — the speed at or below which 85% of vehicles travel. The standard traffic-engineering measure, and more decision-useful than the mean.
**MJPEG** — video delivered as a stream of JPEG images over HTTP. Simple, no client library, bandwidth-heavy.
**RTSP** — the protocol cameras use to serve video. An *input* protocol; browsers cannot play it.
