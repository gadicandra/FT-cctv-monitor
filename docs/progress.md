# Progress log

## Helmet test plan, speed frame fit, .env config, HKI documents (2026-11-09 to 2026-11-12)

- **Helmet testing, stage 1** (data checks + software tests): no date leakage
  between train/val; 2 near-duplicate pairs checked by eye, different people;
  gaps found -- `no_helmet` at night = 3 boxes, MSK night = 0, KEL total 12.
  7 new detector tests (vote threshold, low confidence, two motorcycles side by
  side, rider waiting at the gate, determinism, and the known duplicate when a
  rider's track ID changes) and 2 helmet-evidence retention tests.
  `scripts/eval_helmet_normal.py` measures false alarms per hour on normal
  footage with the production detector; resumable per 5-minute segment.
  First result: KEL 8 Nov evening, 1 h, **0 alarms** (95% upper bound 3/h --
  more footage needed for the <= 1/h target). The one stored violation
  (KEL 4 Nov 10:40) looks like a pedestrian's head associated to a
  motorcycle -- awaiting review.
- **CPU throughput (this laptop, Ryzen 7 5800H, no GPU):** helmet 4K at
  stride 2 = 0.27x real time, 1.15 GB RAM peak; speed ~10-14 fps, ~0.9 GB.
- **Speed frame fit:** larger same-aspect sources are scaled to the
  calibration's frame size; the wizard now saves that size.
  `scripts/import_calibration.py` loads a JSON calibration into the DB.
- **Config in `.env`** (python-dotenv, template `env.example`). Credential
  refs must hold the token only, not the full URL.
- **HKI (copyright) documents:** `docs/hak_cipta/build_hki.py` builds
  `manual_book.pdf` (plain-language user guide, real screenshots) and
  `source_code.pdf` (core speed + helmet code, comments stripped and
  AST-checked identical to the program).

## Operations, Speed Records tooling, tracker tuning, brand UI, copyright (2026-10-07 to 2026-11-02)

Work done after the M1.6 live-camera calibration. None of it is a new PRD
milestone; all of it is on `main`. Measured numbers below come from the
test clips (`Video_DTNTF_3/4`) and have **not** been confirmed on the live
camera.

### Operations (2026-10-07)
- **SQLite WAL mode** and a configurable database path
  (`SMART_CCTV_DB_PATH`, default `backend/smart_cctv.db`) in
  `backend/app/db/database.py`, so the worker writing records no longer
  blocks API reads.
- **`scripts/backup_database.py`**: consistent snapshot via sqlite3's
  `.backup()` API (a plain file copy could miss data still in the WAL
  file). Backups go to `SMART_CCTV_BACKUP_DIR` (default
  `~/.smart-cctv-monitor/db-backups`), older than 30 days are deleted.
  Not self-scheduling; needs a cron entry.
- `docs/quickstart.md` rewritten for the auth/RTSP/DB state;
  `docs/deployment_plan.docx` added.

### Speed Records page
- **Filters**: speed range (min/max) in addition to camera, class,
  overspeed-only and From/To.
- **Snapshot ZIP download** (`GET /api/speed-records/snapshots.zip`,
  `.../snapshots-count`): bundles the snapshots matching the filters,
  capped at 500. Only overspeed records have a snapshot (FR-16).
- **Delete** (`DELETE /api/speed-records`): deletes the records matching
  the current filters plus their snapshot files; with no filter it deletes
  everything. The button reads "Delete filtered" / "Delete all" and the
  confirm dialog shows the exact count. Invalid filter -> 422 before
  anything is deleted.
- **Export Excel** (`GET /api/speed-records/export.xlsx`): columns
  ID, CAMERA, DATE, TIME, CLASS, SPEED, STATUS for the filtered records.
  Written by `backend/app/services/xlsx_export.py` with the standard
  library only (no new dependency; switch to openpyxl if formulas/charts
  are ever needed). Date/time use the browser's UTC offset
  (`tz_offset_minutes`) so the sheet matches the table. Capped at 100000
  rows.
- **Record timestamps**: the worker now stores `entry_timestamp` /
  `exit_timestamp` (naive UTC; exit = save time, entry = exit minus
  elapsed). The API serves them with a trailing `Z`; filters accept
  offsets. They come from the server clock, not the camera's on-screen
  clock. **Records created before 2026-10-13 have no timestamps** (shown
  as "—"); a backfill from `created_at` was offered but not done.
- Login page: show/hide password toggle.

### Tracker stability (2026-10-14)
- `vision/config.py` `NMS_IOU_THRESHOLD = 0.5` and the new
  `configs/tracker/bytetrack.yaml` (stock ByteTrack keys with
  `match_thresh` 0.8 -> 0.9); `VehicleTracker` uses both by default.
- Measured over 5 clips / 2117 frames: duplicate box pairs 324 -> 1,
  ID hand-offs 15 -> 2, unique IDs 112 -> 57, short tracks 32 -> 7. Class
  flips on a track went 1 -> 4 (label only; speed keys off the ID). End to
  end with calibration: `Video_DTNTF_3` completed 1 -> 2, `Video_DTNTF_4`
  12 -> 17; speeds unchanged.
- Tried and rejected: larger `track_buffer`, `new_track_thresh` 0.35
  (-15% detections), `agnostic_nms`, `imgsz` 960/1280 (19/10 fps, below
  the camera's 24 fps), `match_thresh` 0.95, ROI cropping.
- **Processing FPS must stay >= the camera's FPS**: on `Video_DTNTF_4`
  completed passes fell 17 @24fps -> 4 @12fps -> 2 @8fps. Do not raise
  `imgsz` or the model size on CPU-only hardware.

### Timeout diagnostics (2026-10-08, 2026-10-16)
- A track that crossed one line but never the other logs a WARNING with
  how long ago it was last detected and its confidence then.
- If the track was first detected *after* the entry line, the warning says
  so. Those vehicles can only ever cross the exit line, so the fix is to
  move the entry line closer to the camera, not to tune the tracker. In
  the test clip 7 of 7 exit-first drops were of this kind (small far-field
  vehicles first detected past the line).
- Live camera 305: entry line is the user's decision to redraw in the
  calibration wizard (no new measurement needed). On `Video_DTNTF_4`,
  shifting it 15% toward the exit line gave 23 completed passes, but a
  shorter zone raises timing-quantisation error, and a 30% shift made
  `Video_DTNTF_3` worse. Shift modestly and watch the new WARNINGs.

### UI (2026-10-28)
- New palette replaces the earlier black/white/yellow/dark-navy scheme:
  navy `#01416B`, yellow `#FDD402`, grey `#D9D9D9`, white `#FFFFFF`,
  text black. **Light theme is now the default** (navy sidebar); a navy
  dark theme stays behind the toggle. Yellow is never used for text on
  white (navy `--accent-text` instead).
- Polish layer: sidebar icons, shadows, page-enter animation, sticky
  table header with striped rows, focus rings, larger touch targets on
  mobile, guided empty state on the Cameras page.

### Copyright preparation (2026-10-28)
- `LICENSE` (all rights reserved, UU 28/2014, holder `ZaiskyDNA`),
  `THIRD_PARTY_NOTICES.md` (licenses read from installed package
  metadata; Ultralytics is AGPL-3.0), a copyright header in every
  `.py`/`.js`/`.css`/`.html` file, and a copyright line in the sidebar and
  login page.
- `docs/hak_cipta/panduan_pendaftaran.md`: registration checklist and a
  draft work description. **Open decisions**: who the copyright holder is
  (campus vs. author), legal name for the DJKI form, licence choice, and
  the AGPL question before any distribution. Verify current DJKI
  requirements on the official site; this is not legal advice.

## Admin UI redesign + speed-limit quick-edit (2026-09-30)

The person asked for the Admin UI to look less templated/AI-generated,
using two reference screenshots (`reference UI/Gambar 1.webp`,
`Gambar 2.webp` -- a dark ops-dashboard style) and an explicit palette
constraint: black, white, yellow, and dark navy blue only. Also two
mandatory features (fullscreen, dark/light mode) and a layout change
(left sidebar instead of top navbar, hamburger drawer on mobile), driven
by follow-up feedback after the first pass.

### What changed

- **Palette**: `frontend/css/style.css` tokens rewritten to exactly 4
  colors (`--bg`/`--text` for black/white, `--accent` for yellow,
  `--navy` for dark navy blue) with a light-mode override block. No
  green/red semantic colors -- "OK/running" uses navy (calm, confident),
  "needs attention" uses an outlined yellow badge, "overspeed/error" uses
  a solid yellow badge (severity communicated by fill weight, not an
  extra hue).
- **Typography**: IBM Plex Sans (UI copy) + IBM Plex Mono (all numeric
  data -- speeds, track IDs, pixel coordinates, timestamps), chosen for a
  data-dense technical tool rather than a marketing page.
- **Dark/light theme toggle**: icon button in the sidebar footer (moon
  icon shown in dark mode = click switches to light, and vice versa).
  Initial theme resolved from `localStorage`, falling back to
  `prefers-color-scheme`, set by an inline `<head>` script on every page
  so there's no flash of the wrong theme on load.
- **Fullscreen** (Live View + Calibrate video panels): NOT implemented
  via the Fullscreen API alone -- `requestFullscreen()` doesn't work on a
  plain `<div>` in every browser (notably iOS Safari has no support for
  it outside `<video>` elements), so the first pass using only that API
  didn't visibly do anything for the person. Fixed by toggling a plain
  `.is-fullscreen` CSS class on the toolbar+panel wrapper (`position:
  fixed; inset:0`), which is what actually guarantees the "fill the
  screen" result everywhere; the real Fullscreen API is still attempted
  as a bonus (hides browser chrome on browsers that support it) but the
  visible behaviour no longer depends on it.
- **Layout: left sidebar, not a top navbar** -- `.app-shell` (flex: fixed
  232px `.sidebar` + `.main-content`) replaces the old sticky top
  `.navbar` on every page. Below 860px, the sidebar becomes an off-canvas
  drawer (`transform: translateX(-100%)`, slid in via a `.open` class)
  triggered by a hamburger button in a slim mobile top bar, with a
  tap-to-close backdrop -- replacing the first pass's horizontal-scrolling
  mobile nav, which the person specifically didn't want.
- **Speed-limit quick-edit**: `PUT /api/cameras/{id}` already accepted
  `speed_limit_kmh` (FR-01/FR-03 validation, 5-150 km/h) -- only the UI
  control was missing. Added a pencil-icon button next to the speed limit
  on each camera card (Cameras page) opening a small modal, and
  `ApiClient.updateCamera()` in `frontend/js/api.js`.
- New shared `frontend/js/ui.js`: theme toggle, sidebar drawer open/close
  (backdrop click and Escape both close it), and the fullscreen toggle
  described above.

### Verification

Checked in a real browser (Playwright) after each pass: login, Cameras
(light and dark), Calibrate (including a real captured 1280x720 DTNTF
reference frame), Live View, Speed Records, Settings, at both a 1600px
desktop width and a 390px mobile width. Fullscreen toggle confirmed
actually filling the viewport with the toolbar's "Exit fullscreen"
button still reachable. Sidebar drawer confirmed open/close on mobile.
Speed-limit edit confirmed against the running server via a direct
authenticated `PUT /api/cameras/305` (not just the UI click, because a
long-lived test browser's HTTP cache served a stale `api.js` mid-session
and masked the real result until confirmed independently): `40 -> 35 ->
40`, calibration left untouched (only `source_url` changes invalidate
it).

No backend Python files changed in this pass (`updateCamera` calls an
endpoint that already existed) -- the existing 105-test suite was not
re-run since nothing it covers changed.

## DTNTF live camera calibration + calibration wizard bug fixes (2026-09-30)

Continuation of M1.6: the live RTSP camera (id 305, 1280x720) got a real
calibration, replacing the placeholder used for the earlier live smoke
test. Also used `Video_DTNTF_4.mp4` (3840x2160, 24fps -- the same
physical DTNTF site as `configs/cameras/dtntf.json`, but a different
export/resolution) as a controlled cross-check with known motorcycle
speedometer speeds.

### Video_DTNTF_4.mp4 -- tentative, single-point back-solved calibration

Re-clicked calibration points at this clip's native 3840x2160 resolution
(FR-06: calibration is only valid at the resolution it was created at).
Assuming the physically-measured `world_height_m=26.25` from
`dtntf.json` would carry over unchanged (same physical camera, "just" a
different export) turned out to be **wrong**: it put a motorcycle pass
with a known ~32 km/h speedometer reading at 47.9 km/h, ~50% over. Most
likely cause: this 4K export has a different field of view/crop than the
substream the 26.25m measurement was taken against, so "same physical
site" did not mean "same `world_height_m`" for this clip. Back-solved
`world_height_m=17.5379` from that one known-speed pass instead --
`configs/cameras/dtntf4.json`, explicitly labeled **TENTATIVE, n=1**,
same lower-confidence caveats as the original M0.5 DTNTF back-solve.

### Two real bugs found and fixed while calibrating the live camera

1. **Calibration wizard's World width/height labels were ambiguous.**
   The World width label ("far/near edge (P1-P2 / P4-P3)") reads as if
   it wants the distance *from* P1-P2 *to* P4-P3 -- it actually wants the
   length of *each* of those edges (equal, by construction). Caused a
   real mis-entry: 26.25m (the genuine P1-P2-to-P4-P3 distance) typed
   into World width instead of World height, giving `zone_distance_m =
   3.57m` instead of the expected ~14.7m. `frontend/calibrate.html`'s
   labels now say explicitly which measurement each field wants.
2. **`camera.status` never became `"calibrated"`.** `create_calibration`
   computed and stored the homography/zone-distance but never touched the
   camera's own status field, so a camera with a valid active calibration
   kept showing `"unconfigured"`. Fixed to bump `unconfigured`/`error` ->
   `calibrated` on a successful save (never downgrades a `running`/
   `degraded` camera).

### Result

After both fixes, the live camera calibrated correctly:
`world_width_m=6.0, world_height_m=26.25` (matching the physically
measured DTNTF site values), `zone_distance_m=14.35m` (~2.4% from the
14.7m on-site measurement -- normal re-click precision, not a scale
error), reprojection error effectively 0px, camera status correctly
`"calibrated"`. The person ran it live and judged the resulting speeds
reasonable.

### Verification

Full suite: 105/105 pass after the `camera.status` fix. Manually
verified end-to-end against the real running server and the
real RTSP camera: wizard save -> `zone_distance_m` sanity-checked against
the on-site measurement -> camera status flips to `calibrated` -> Live
View streams it.

## Login rate limiting (2026-09-25)

PRD Section 15.2: "Rate-limit the login endpoint" -- the one remaining
item from the pilot-readiness auth pass below that was pure code (the
other two open items, GPS-validated accuracy and this camera's real
calibration, both need the person's physical presence, not more code).

`backend/app/services/rate_limit_service.py`: in-memory, per-process,
keyed by the attempted username rather than by IP -- the app sits behind
a reverse proxy (`docs/pilot_deployment_guide.md`), so the IP Starlette
would see is the proxy's, not the real client's, unless
`X-Forwarded-For` is trusted (its own spoofing risk). 5 failed attempts
against a username within 5 minutes locks it out (429 + `Retry-After`)
until the window passes or a correct login resets the counter.

Verified both with 7 new tests (5 unit against the service directly, 2
integration through the real `/api/auth/login` endpoint) and manually
against a real running server: 5 wrong passwords in a row each got 401,
the 6th got `429 {"detail":"Too many failed login attempts. Try again in
299s."}`. Full suite: 105/105 pass.

## Pilot-readiness auth pass (2026-09-25)

The person confirmed the near-term goal is an internal single-camera
pilot (not a broad commercial deployment yet), which changed the
priority list: with the RTSP camera connected, the biggest real gap was
that almost every admin endpoint had **no authentication at all** --
FR-25's login system (M1.5) existed but was only wired into the snapshot
endpoint. Anyone reaching the server could create/delete cameras, change
calibrations, start/stop processing, or edit retention settings without
logging in.

### What was built

- Every router except `auth.router` now declares
  `dependencies=[Depends(get_current_user)]` -- `cameras.py`,
  `streams.py`, `records.py`, `calibrations.py`, `settings.py`. Chosen
  over annotating individual endpoints specifically because that's what
  let `POST /api/cameras/test-connection` (M1.6, FR-02) ship without
  anyone deciding to leave it open -- a router-level default can't be
  silently skipped by a future endpoint the way a per-function annotation
  can.
- `backend/app/main.py`: CORS `allow_origins` is now `CORS_ALLOWED_ORIGINS`
  (env var, empty by default) instead of `["*"]"`.
- `frontend/js/auth-nav.js`: every protected page now redirects to
  `/login.html?next=<path>` if the session check fails, instead of
  rendering a page full of failed API calls. `login.html` honors `next`
  (validated as a same-site relative path only, to avoid an open
  redirect) and sends the person back where they were headed.
- `tests/auth_helpers.py` (new): every integration test that drives the
  API through `TestClient` needed a real login first. Centralized rather
  than duplicated per file --
  `create_test_user()`/`login(client)`/`delete_test_user()`.
- `docs/pilot_deployment_guide.md` (new): reverse-proxy/HTTPS setup
  (Caddy, with-a-real-hostname and internal-IP-only variants), the
  environment variables an operator needs
  (`DTNTF_RTSP_TOKEN`/`SNAPSHOT_STORAGE_DIR`/`CORS_ALLOWED_ORIGINS`),
  first-run setup, and the retention cron entry. Also states plainly what
  is *still* not pilot-ready (no GPS-validated accuracy numbers exist;
  the RTSP camera has no real calibration yet; no login rate limiting) so
  "pilot-ready" doesn't quietly drift into "production-ready" in anyone's
  head.

### Verification

- Full suite: 98/98 pass (12 integration tests updated to log in first;
  one test renamed -- `test_capture_rejects_rtsp_source` was already
  stale from the M1.6 RTSP work earlier this session, since RTSP capture
  is no longer rejected outright, just fails cleanly for an unreachable
  source).
- Manual, real browser: visited `/` logged out -> redirected to
  `/login.html?next=%2F`; logged in -> redirected back to `/` with a
  working Cameras page; clicked Logout -> redirected to `/login.html`
  again. `GET /api/cameras` unauthenticated via curl -> 401.

## M1.6 — RTSP integration, real camera (2026-09-24 to 2026-09-25)

### Real connectivity established

The DTNTF camera's real RTSPS URL (UniFi Protect, `rtsps://10.2.10.70:7441/...`)
was reachable only from the campus network/VPN -- confirmed by TCP
connect + ICMP both failing from off-campus, then both succeeding once
the person reconnected. `ffprobe` and this milestone's `RTSPCapture`
(built ahead of time against mocks, M1.6 prep) both opened the real
stream on the first real-camera attempt: h264, **1280x720, 24fps** --
yet another resolution distinct from every file-based test video, so
this camera will need its own fresh calibration before real speed
numbers are meaningful (not done here, deliberately -- see the M1.6
"Video_DTNTF_4" investigation above for why a person, not Claude, should
click the calibration points).

### What was built (in the agreed order: FR-05 support -> FR-02 -> FR-24)

1. **RTSP reference-frame capture (FR-05)**: `frame_capture_service.py`
   now branches on `source_type`, using the new `RTSPCapture` for `rtsp`
   cameras instead of rejecting them outright. Verified against the real
   camera through the actual `POST/GET .../calibrations/reference-frame`
   endpoints -- captured a real 1280x720 JPEG, redisplayed it, confirmed
   the token never appears in server logs.
2. **Credential handling (PRD Section 15.1)**: `rtsp_credential_service.py`
   -- a camera's `source_url` holds a `{credential}` placeholder (e.g.
   `rtsps://10.2.10.70:7441/{credential}?enableSrtp`), `credential_ref`
   names an environment variable holding the real secret, resolved only
   in memory at connection time. Never stored, logged, or returned from
   any endpoint with the secret filled in.
3. **FR-02 (test camera connection)**: `connection_test_service.py`,
   using `ffprobe` as a subprocess (not `cv2.VideoCapture` directly --
   OpenCV's Python bindings don't expose FFmpeg's underlying error text,
   and that text is what actually distinguishes failure reasons).
   **Important finding, tested live against the real camera with a
   deliberately wrong host and a deliberately wrong token**: UniFi
   Protect's RTSPS does **not** send a standard RTSP 401 Unauthorized for
   a bad credential -- it manifests as `IO error: Connection timed out`
   at the TLS layer, byte-for-byte indistinguishable from a genuine
   network timeout at this protocol layer. `auth_failed` classification
   still exists in the code (for camera brands that do send a real 401),
   but for UniFi Protect specifically, a wrong token will be reported as
   `timeout`, not `auth_failed` -- a real limitation of what this
   camera's protocol exposes, not a gap in the implementation. A clean
   `unreachable` host (wrong IP) does classify correctly, tested live.
4. **FR-24 (RTSP resilience), full worker integration**:
   `CVWorker._process_loop` now drives a unified `capture.read()` loop
   (added `.read()` to `VideoFileCapture` so both capture types share one
   interface) instead of `VideoFileCapture.frames()`. A single failed
   RTSP read is tolerated as likely network jitter (up to
   `MAX_CONSECUTIVE_RTSP_READ_FAILURES`); past that, status goes
   `"error"`, `RTSPCapture.reconnect_with_backoff()` is called (now
   interruptible via a `stop_check` callback so `stop()` isn't stuck
   waiting out a long backoff sleep), and on success every piece of
   in-flight state is rebuilt from scratch -- new `VehicleTracker`, new
   `SpeedEstimator`, cleared trails -- because track IDs from before a
   gap cannot be trusted after it, and a stale `SpeedEstimator` could
   otherwise silently emit a record spanning the outage. Found and fixed
   a real bug while building this: `_run()`'s finally block only
   auto-transitioned `"running"` to `"stopped"`, so a `stop()` landing
   while status was `"error"` mid-outage left it stuck at `"error"`
   forever -- fixed to also transition when the halt was a deliberate
   stop (`stop_event.is_set()`), not an unrecovered failure.

### Verification

- Unit tests (mocked, no network): `RTSPCapture` connect/redact/backoff/
  stop-interruption (9), credential resolution (4), the RTSP branch of
  `capture_reference_frame` (4), `connection_test_service`'s
  classification for every documented failure text including the UniFi
  timeout-vs-auth-failed case (10), and the worker's stop-during-outage
  status fix (2) -- 29 new tests, all passing alongside the existing 76.
- **Live smoke test against the real camera** (`CVWorker` driven directly,
  bypassing the DB, with placeholder calibration values -- not a real
  calibration, just enough to satisfy FR-06's reprojection check so the
  pipeline would run): 18+ seconds of continuous real RTSP video through
  the full detect -> track -> speed-estimate -> annotate -> frame-buffer
  pipeline, processing FPS climbing to ~30-32 against the 24fps source
  (comfortably real-time), 409 frames processed, one speed record
  produced (proving the whole chain fires, not a meaningful speed number
  -- the calibration was a placeholder), `stop()` returning in 0.02s with
  a clean final status.

### Known gaps

- **The reconnect-after-a-real-outage path is not verified against the
  real camera** -- only against mocks. Deliberately forcing the shared
  campus camera or this machine's own network offline to test it live
  was judged too disruptive/risky to attempt. The backoff/retry mechanism
  itself (`RTSPCapture.reconnect_with_backoff`) is unit-tested including
  interruption by `stop()`; what's unverified is only the "does a real
  UniFi Protect camera's stream actually come back the way ffprobe/OpenCV
  expect after a real drop" question.
- **This camera has no real calibration yet** -- 1280x720 is a new
  resolution, distinct from every prior video. Speed estimation from this
  camera isn't meaningful until someone calibrates it for real through
  the wizard.
- PRD's FR-18 "latency does not grow over 30 minutes" (carried over from
  M1.4) could now actually be tested against this genuinely continuous
  source -- not done yet in this session.

## M1.5 — Auth, overspeed, snapshots (2026-09-23)

### What was built

- **FR-25 (Admin login)**: `users`/`user_sessions` tables, Argon2id
  password hashing (`argon2-cffi`), session-cookie auth
  (`POST/GET /api/auth/{login,logout,me}`), and
  `backend/app/api/dependencies.py::get_current_user` as a reusable
  dependency for gating individual endpoints. `scripts/create_admin.py`
  is the only way to create an account — no signup endpoint, no default
  account ships in the repo, and the script refuses a duplicate username.
- **FR-16 (Snapshot capture)**: on an overspeed record, `worker.py` saves
  the fully-annotated frame (bounding box, speed label, zone lines — the
  frame an operator would actually see, not the bare detection frame)
  via `backend/app/services/snapshot_service.py`, to
  `SNAPSHOT_STORAGE_DIR` (env-configurable, defaults outside the repo and
  outside the web root). A storage failure is caught and logged, never
  blocks the speed record write. Served only through
  `GET /api/speed-records/{id}/snapshot`, gated by `get_current_user`.
- **FR-17 (Retention)**: a single-row `retention_settings` table,
  editable via `GET/PUT /api/settings` and `frontend/settings.html`
  (defaults 30 days for snapshots, 365 for speed records — "configured
  values are surfaced in the admin UI, not buried in a config file," per
  FR-17's acceptance). `scripts/run_retention_cleanup.py` does the actual
  deletion; it does **not** self-schedule — an external cron entry is
  still needed to run it periodically, and that entry is a deployment
  step this repo can't itself provide.

### Verification

- 23 new unit/integration tests (auth service, snapshot service,
  retention service, settings endpoint), all passing.
- Manual, end-to-end, against a real running server: created a temporary
  admin account, logged in through an actual browser, confirmed the nav
  bar's auth status updated, opened an authenticated snapshot link and
  saw the annotated frame (bounding box + `29.5 km/h` label) render
  correctly, logged out and confirmed the same link now 401s. Ran a
  camera with an artificially low speed limit to force 5 overspeed
  events end-to-end and confirmed 5 snapshot files landed outside the
  repo with no PII in their filenames. All test accounts, cameras, and
  snapshot files were cleaned up afterward.

### Known gaps

- FR-26 (server-side authorization on every endpoint, operator vs.
  supervisor roles) is explicitly M2. `get_current_user` only proves
  *someone* is logged in; besides the snapshot endpoint, nothing else is
  gated yet, and that's deliberate, not an oversight.

## M1.4 — Live view + dashboard (2026-09-22)

### What was built

Two pre-existing bugs surfaced while building this milestone (neither
introduced by M1.4's own work) and got fixed alongside it:

1. `GET /api/cameras/stream` (FR-18, built in M1.1) had been unreachable
   through a browser since M1.3's camera-CRUD work added
   `GET /{camera_id}` to `cameras.router` and registered that router
   *before* `streams.router` — Starlette matched `/stream` against the
   int-typed path param first, failed int parsing, and returned a wrong
   422 before `streams.router`'s own route ever got a chance. Fixed by
   registering `streams.router` first in `main.py`.
2. `GET /api/cameras/status` never included `camera_id`/`camera_name`, so
   the Cameras page's "Running (Live)" badge comparison
   (`activeWorker.camera_id === cam.id`) always compared `undefined` to a
   number and silently failed. Fixed by threading `camera_id` through
   `worker_manager.py`'s `camera_config` into `CVWorker.get_status()`.

Then the actual milestone work:

- `frontend/live.html` (FR-18): renders the annotated MJPEG stream for
  whichever camera is currently running, plus a recent-detections panel
  polling `GET /api/speed-records` on its own separate schedule (FR-19).
- FR-20: `GET /api/speed-records` gained real filtering (`camera_id`,
  `vehicle_class`, `overspeed_only`, `start_time`/`end_time`) and
  pagination — it had been silently ignoring the `page`/`page_size`
  fields its own response already claimed to support, always returning
  the latest 50 rows regardless. Also fixed `frontend/records.html`,
  which had never actually rendered anything: it called
  `.forEach()`/`.length` on the API's `{items, total, ...}` response
  object as if it were a bare array — a bug present since the M1.3
  frontend was first written against an API shape that had already
  changed in M1.2.
- `tests/integration/test_fr19_data_channel.py`: opens the video stream,
  reads one chunk, abandons the connection (same shape as a browser tab
  closing), then confirms the worker doesn't error and frame/record
  counts don't regress afterward.

### Known gaps

- PRD §20's FR-18 acceptance — "latency does not grow over 30 minutes" —
  remains **unverified**. The test video clips finish in seconds, so
  there's no way to run a genuine 30-minute session against them.
  Deferred until M1.6 gives a real, continuous RTSP source, rather than
  built against an artificial looped-video substitute.

## M1.3 — Admin UI & Calibration Wizard (2026-09-22)

### What was built

- Repository cleanup (see the dedicated section below): removed three
  stray tracked files, documented FR-18/overspeed/snapshot as
  pre-existing M1.1 scope creep rather than M1.3 work.
- `backend/app/services/frame_capture_service.py` + two new
  `calibrations.py` endpoints (FR-05): capture and redisplay a reference
  frame from a file-source camera (RTSP capture correctly rejected —
  `vision/video/capture.py` is file-only until FR-24/M1.6).
- `frontend/calibrate.html` + `frontend/js/calibrate.js` (FR-06/FR-08): a
  5-step canvas wizard — capture frame, click the ground-plane
  quadrilateral in the exact FAR-LEFT/FAR-RIGHT/NEAR-RIGHT/NEAR-LEFT
  order `vision/calibration/homography.py` requires, click entry/exit
  lines, enter real-world dimensions, submit. Replaces the previous
  placeholder ("paste a raw JSON payload") modal, which was never
  intended as the real UI.
- `docs/calibration_guide.md`: a step-by-step guide with 10 real
  screenshots from an actual run through the UI. This is what actually
  satisfies PRD §20's M1.3 Definition of Done ("a person who has not seen
  the code calibrates a camera in under 15 minutes using only
  `docs/calibration_guide.md`") — the wizard alone didn't.

### Verification

- Full wizard flow run against a real captured frame from
  `Video_DTNTF_2.mp4` in an actual browser (Playwright): captured the
  frame, clicked all 8 points, got back a computed zone distance and a
  near-zero reprojection error.
- The demo camera used to generate the guide's screenshots was deleted
  afterward — it does not establish a production calibration for the
  real DTNTF camera. That's left for a person to do deliberately,
  following the new guide.

## Repository cleanup and M1.4 scope-creep note (2026-09-22)

### What changed

Removed three stray tracked files that were not part of any milestone's
actual deliverable: `run_commits.sh` (a one-time replay script for the
M0.4 commit history, hardcoding a branch name no longer in use),
`select_calibration_points_screenshot_07.09.2026.png` (a screenshot
committed to the repo root, against the "never commit snapshots"
convention), and `DEPLOYMENT_GUIDE.md` (a "production deployment" guide
written against the M0.2-era pipeline only — no mention of the backend,
database, or frontend added since — premature for a project that has
neither auth (M1.5) nor Docker (M2) yet). All three entered the repo in
the same commit (`34a25ac`, mislabeled `"feat: edit README.md"`, which
actually carried the entire M1.1 milestone).

### Known scope note: FR-18/overspeed/snapshot predate M1.3, belong to M1.4

`CLAUDE.md`'s M1.3 out-of-scope list names "operator live view, overspeed
detection/snapshots (M1.4)." PRD.md's milestone table agrees (FR-18–20 are
M1.4). However, this functionality already exists in the codebase, built
during M1.1 (see the M1.1 section below) rather than added now:

- `backend/app/api/streams.py` + `backend/app/services/frame_buffer.py` —
  the FR-18 MJPEG live-stream endpoint, built and verified as part of
  M1.1's own hard-gate check ("start/stop from `/docs`," manually verified
  against a live browser tab on the stream).
- `is_overspeed` — computed in `worker_manager.py`/`worker.py` and exposed
  via `GET /api/speed-records`, rendered as a badge in
  `frontend/records.html`.
- `snapshot_path` — a column on `speed_records` (M1.2 schema) and exposed
  as `has_snapshot` in the records API; no actual snapshot-capture logic
  exists anywhere, only the placeholder field.

This is not new work from this cleanup session — it is pre-existing scope
creep from M1.1, flagged here so it is not mistaken for M1.3 work. Per
the person's decision, it is left as-is (it is functional and covered by
passing tests) rather than stripped or hidden; M1.4 should be scoped as
"build the operator-facing dashboard/UI around this existing plumbing,"
not "build live view/overspeed/snapshots from scratch."

## Calibration update — physical distance remeasurement (2026-09-21)

### What changed

`world_height_m` in `configs/cameras/dtntf.json` updated from **10.0m to
26.25m**, based on a revised on-site physical measurement of the distance
from the calibration quad's P1–P2 (far) edge to its P4–P3 (near) edge.
The entry-to-exit distance was independently measured on-site as 14.7m;
the homography-computed zone distance is 14.1265m (~4% difference).

This is the third calibration iteration for this value:
1. **12.7105m** (M0.5) — back-solved from a single stopwatch pass, never
   physically measured. Known circular.
2. **10.0m** (post-M0.5) — first on-site measurement with a measuring
   wheel. Cross-checked against a zone distance measurement (~5.4m).
3. **26.25m** (current) — revised on-site measurement. The previous 10.0m
   measurement was superseded by this more accurate measurement.

### Calibration verification

```
Camera: DTNTF
Frame: 1464x828 @ 29.583333 fps
World dimensions: 6.0m (width) x 26.25m (height)
Reprojection error: 0.000000px on all 4 points [OK]
Computed zone distance (FR-08): 14.1265m
```

Zone distance cross-check: computed 14.1265m vs. independently measured
14.7m on-site — the two agree to within ~4%, providing a second
independent physical measurement that confirms the homography's scale is
in the right ballpark.

### Reprocessed video (`Video_DTNTF_2.mp4`)

Old processed video (`Video_DTNTF_2_speed.mp4`, computed under the 10.0m
calibration) was deleted and reprocessed under the new 26.25m calibration.

| Track | Class | Speed (km/h) | Direction | Frames | Zone (m) |
|---|---|---|---|---|---|
| 42 | motorcycle | 25.9 | masuk | 260–318 | 14.1265 |
| 63 | motorcycle | 29.5 | masuk | 356–407 | 14.1265 |
| 102 | car | 22.8 | masuk | 504–570 | 14.1265 |
| 166 | motorcycle | 22.1 | masuk | 554–622 | 14.1265 |
| 172 | car | 25.1 | masuk | 623–683 | 14.1265 |

| | |
|---|---|
| Vehicles completed | 5 |
| Speed range | 22.1 – 29.5 km/h |
| Mean / median | 25.1 / 25.1 km/h |
| Implausible (FR-12) | 0 |
| Timed out | 0 |
| Ghost tracks excluded | 27 |

Speeds are higher than the previous 10.0m calibration run (which produced
~9.9–11.3 km/h range), as expected — the new calibration more than doubles
the zone distance (14.1265m vs. ~5.38m), which proportionally scales up
all computed speeds.

### Impact on previous accuracy metrics

**All M0.5 accuracy numbers are invalidated.** The M0.5 accuracy report
(`docs/accuracy_report.md`) was computed under the back-solved 12.7105m
calibration (zone distance 6.8402m). The current calibration (26.25m,
zone 14.1265m) produces fundamentally different speeds — the M0.5
per-vehicle errors, MAE, MAPE, and bias figures do not apply and must not
be cited. A fresh `evaluate_accuracy.py` run against new ground truth
(ideally GPS-logged, per PRD §17.1) is required before any accuracy claim.

### Remaining calibration gap

The physical distance measurement (steps 1–2 of the calibration debt from
M0.5 and CLAUDE.md) is now resolved. What remains:
- Collect at least 10 GPS-logged ground-truth passes across a speed range
  and both directions (PRD §17.1).
- Re-run `scripts/evaluate_accuracy.py` against that independent ground
  truth.

## M1.2 — Persistence (2026-09-16)

M1.2 adds a SQLite database layer via SQLAlchemy and Alembic, moving from in-memory processing to persistent sessions.

### What was built

- `backend/app/db/database.py` and `backend/app/db/models.py` — SQLAlchemy configuration and Models for `cameras`, `calibrations`, `processing_sessions`, and `speed_records` according to PRD section 12.1.
- `backend/alembic/` — Migrations system set up. `alembic upgrade head` applies the initial M1 schema.
- `backend/app/services/worker_manager.py` — Updated `start_camera` to accept a DB Session, upsert `Camera` and `Calibration` entries, and create a `ProcessingSession` before spinning up the CV Worker.
- `backend/app/services/worker.py` (`CVWorker`) — `start()` now raises `CalibrationError` synchronously (closing the FR-22 HTTP 409 issue). The worker persists `SpeedRecord`s and updates its `ProcessingSession` with `stopped_at`, `stop_reason`, and throughput stats when execution ends.
- `backend/app/api/cameras.py` — Rejects `POST /api/cameras/start` with 409 if the camera is uncalibrated.
- `backend/app/api/records.py` — Rebuilt `GET /api/speed-records` to query SQLite natively. 

### Issues fixed
- Addressed the M1.1 "Issues encountered" where `POST /api/cameras/start` did not return a 409 for uncalibrated cameras. This is now fully tested and enforced by the boundary checks.

## M1.1 — worker + API (2026-09-11)

Controllable pipeline milestone (PRD §20 hard gate: "Start/stop from
`/docs`. `test_boundaries.py` passes. 20 start/stop cycles leak no threads
or file descriptors."). No accuracy work this milestone — the calibration
debt from M0.5 (see below) is untouched and still applies to every speed
number the web pipeline produces.

### What was built

- `backend/app/main.py` — FastAPI app factory. Owns the single
  `WorkerManager` instance on `app.state`, wires up CORS (wide open,
  M1-development-only — see the code comment), and mounts three routers.
- `backend/app/services/worker_manager.py` — the only class
  `backend/app/api/` may import to reach the CV pipeline (FR-22/FR-23). One
  `CVWorker` at a time; `start_camera()` rejects with `CameraAlreadyRunningError`
  (→ HTTP 409) only while a worker is genuinely still running — a worker
  that finished or errored on its own is replaced, not treated as blocking.
  Also reshapes `vision.speed.line_crossing.SpeedRecord` into the API's
  JSON shape (joins in `direction_a/b_label`, computes `is_overspeed`) so
  `backend/app/api/records.py` never has to know that dataclass exists.
- `backend/app/services/worker.py` — `CVWorker`, the only module under
  `backend/` allowed to import `vision/`. Runs the same
  detect → track → speed-estimate → annotate pipeline as
  `scripts/run_speed.py`, as a start/stop-able daemon thread instead of a
  run-to-completion script. Publishes the latest annotated frame as
  already-JPEG-encoded bytes (`FrameBuffer`), current status, and completed
  `SpeedRecord`s, all behind one lock.
- `backend/app/services/frame_buffer.py` — thread-safe latest-frame-wins
  store (FR-18's delivery policy): holds at most one frame, every write
  replaces the previous one, a slow reader gets the newest frame instead of
  a growing backlog.
- `backend/app/api/cameras.py` — `POST /api/cameras/start` (body:
  `{"config_path": "configs/cameras/dtntf.json"}`), `POST
  /api/cameras/stop`, `GET /api/cameras/status`.
- `backend/app/api/streams.py` — `GET /api/cameras/stream`, MJPEG
  (`multipart/x-mixed-replace`) over a 40ms poll loop, ends the stream
  (not an error) on either a disconnected client or a stopped camera.
- `backend/app/api/records.py` — `GET /api/speed-records`, in-memory only
  (Section 12 persistence is M1.2, not built yet).
- `tests/test_boundaries.py` — FR-23 enforcement: walks the AST of every
  file under `backend/app/api/` and `vision/` and fails if either imports
  something on the wrong side of the boundary.
- `tests/integration/test_lifecycle.py` — FR-22 hard gate: 20 real
  start/stop cycles against the real DTNTF config/model/video, asserting
  flat thread and fd counts.

Known, accepted simplification vs. the offline pipeline
(`scripts/run_speed.py`): ghost-track filtering
(`find_ghost_track_ids`) pre-scans an entire video before speed estimation
starts, which requires seeing a track's whole lifetime in advance — a
live/streaming worker can't do that. Not reproduced here; stays an
offline/batch technique. Documented in `backend/app/services/worker.py`'s
module docstring.

### FR-22 / FR-23 verification

Both hard-gate tests run against the real DTNTF model/video, not mocks:

```
$ .venv/bin/python3 -m unittest tests.test_boundaries -v
test_api_does_not_import_vision_stack ... ok
test_vision_does_not_import_web_stack ... ok
OK (2 tests)

$ .venv/bin/python3 -m unittest tests.integration.test_lifecycle -v
test_20_start_stop_cycles_leak_no_threads_or_fds ... ok
test_double_stop_is_idempotent ... ok
test_rapid_start_then_immediate_stop ... ok
OK (3 tests, 42.4s)
```

Full suite (`python -m unittest discover tests`): 31/31 pass, 47.6s.

Manually verified the end-to-end flow through `/docs` (Swagger UI) plus a
live browser tab on the stream, per PRD §20's "start/stop from `/docs`"
wording:

1. `GET /docs` — all five endpoints listed and expandable.
2. `POST /api/cameras/start` with
   `{"config_path": "configs/cameras/dtntf.json"}` via "Try it out" →
   `200 {"status": "started", "camera_name": "DTNTF"}`.
3. `GET /api/cameras/stream` in a second tab → live annotated MJPEG:
   bounding boxes, track IDs, class + confidence labels, entry/exit lines,
   dual FPS overlay. Confirmed it's actually live (not one static frame) by
   screenshotting twice a few seconds apart and seeing different track IDs
   and vehicle positions.
4. `GET /api/speed-records` → records accumulate as vehicles complete the
   zone (3 records appeared over one short run — track 42 motorcycle
   12.56 km/h, track 63 motorcycle 14.28 km/h, track 102 car 11.04 km/h,
   all `quality_flag: "plausible"`), correctly joined with
   `direction`/`is_overspeed`/`applied_speed_limit_kmh`.
5. `POST /api/cameras/stop` → `200 {"status": "stopped"}`. The stream tab's
   multipart response ended (browser shows it as a static final frame, not
   a hung connection). `GET /api/cameras/status` → `{"status":
   "no_camera"}` (an explicit `stop_camera()` call clears the worker
   reference entirely, not just marks it `stopped` — see
   `worker_manager.py`'s class docstring).

### Resource leak test results (FR-22)

Ran an instrumented variant of the 20-cycle test standalone to get actual
numbers (the real test only asserts equality, it doesn't print counts):

```
baseline: threads=3 fds=7
cycle  0: 2.45s  threads=4 fds=8   <- transient, worker thread still
                                       unjoining at the moment of measurement
cycle  1..19: 2.04-2.10s  threads=3 fds=7   <- flat every cycle after
after 20 cycles: threads=3 fds=7
first 5 avg: 2.16s   last 5 avg: 2.07s
```

Thread and fd counts return to baseline after every cycle from cycle 1
onward — no accumulation. Per-cycle time is flat (~2.05-2.10s, dominated by
the test's fixed 2s wait, not by YOLO model reload, which turned out to
cost only ~50-100ms despite `start_camera()` constructing a fresh `CVWorker`
— and therefore reloading the model from disk — every cycle) — no upward
trend that would indicate a leak.

### Processing FPS through the web pipeline (vs. M0.4 offline)

M0.4/M0.5 never recorded a `scripts/run_speed.py`-specific FPS figure
(only M0.2/M0.3's `run_offline.py` detect+track+annotate+trail+write
numbers: 24.10 / 24.17 FPS — see the table below in the M0.3 section).
That's the closest apples-to-apples offline baseline available.

Measured the web pipeline's real wall-clock throughput by polling
`GET /api/cameras/status` once per second and taking `frames_processed`
deltas (more reliable than the endpoint's own `fps` field, which is a
30-frame moving average still filling up during the first ~1.5s after a
model reload):

- Frames 31 → 285 over t=4.1s → t=16.35s: **~20.7 FPS** steady-state
  average, detect + track + speed-estimate + annotate + JPEG-encode +
  publish-to-buffer, per frame, in the worker thread.
- The endpoint's own moving-average `fps` field settled in the **20-28
  FPS** range over the same run, consistent with the wall-clock figure
  once its window fills.

Comparable to the M0.3 offline baseline (24.17 FPS) despite the extra
speed-estimation and JPEG-encoding work, and despite not writing an output
video file to disk — the web pipeline swaps "encode to file" for "encode
to an in-memory JPEG buffer," which turned out to be roughly a wash.

### Issues encountered

- **`POST /api/cameras/start` does not fully satisfy FR-22's literal
  acceptance text.** FR-22 says `start` should be rejected with HTTP 409
  if the camera is uncalibrated (in addition to already-running or
  concurrency-limit-reached). What's actually implemented: `CVWorker.start()`
  runs the FR-06 reprojection check synchronously before spawning the
  processing thread, but a `CalibrationError` there is swallowed into
  `status: "error"` on the worker, not raised — so `cameras.py`'s
  `start_camera()` has nothing to catch, and the HTTP response is always
  `200 {"status": "started", ...}` even when calibration will fail. The
  caller has to poll `GET /api/cameras/status` afterward to discover
  `status: "error"`. Only the already-running case actually produces a 409
  today. Not fixed this milestone — flagging it here rather than silently
  reinterpreting FR-22 or fixing it without sign-off, since M1.1 was scoped
  as "worker + API," not "close every FR-22 gap." Worth a decision before
  M1.4 (the operator-facing live view) leans on this endpoint's status
  code to report calibration failures.
- No other issues — dependencies, model weights, and all three test videos
  needed for the lifecycle test were already present in the environment;
  no flaky runs across the two full test-suite passes and the standalone
  instrumented run.

## M0.5 — accuracy v1 (2026-09-10)

Full numbers, per-vehicle detail, and all caveats live in
`docs/accuracy_report.md` (PRD §17.4 format) — this section is the
narrative of how M0.5 unfolded, not a duplicate of the report.

### Recalibration: entry/exit lines split from the calibration quad

M0.4 had painted itself into a corner: forcing `entry_line`/`exit_line` to
be the calibration quad's own `P1->P2`/`P4->P3` edges meant the
geometrically-correct far edge sat in the detector's blind spot, but
moving it inward (M0.4's fix) meant it was no longer really an edge of the
quad — an unresolvable dilemma as long as the two were coupled.

Fixed by decoupling them. `scripts/select_calibration_points.py` rebuilt
from a 4-click single-stage tool into an 8-click, 3-stage one: quad (P1-P4,
homography only, made as large as possible), then entry line (E1/E2,
independently clicked), then exit line (X1/X2, independently clicked).
`vision/calibration/homography.py` needed **no changes** —
`compute_zone_distance(entry_line, exit_line, homography)` already took
both lines as independent parameters; grepping all of `vision/` and
`scripts/` confirmed nothing anywhere assumed they had to equal quad edges.
Verified numerically with a synthetic entry/exit pair touching neither quad
edge: reprojection error stays 0, `zone_distance_m` computes correctly.

New DTNTF calibration: `image_points=[[415,288],[575,239],[1263,431],[684,755]]`,
`entry_line=[[453,357],[690,271]]`, `exit_line=[[1259,428],[683,752]]`.
Reprojection error 0.000000px on all 4 points — worth stating plainly that
this check is guaranteed near-zero for *any* positive `world_width_m`/
`world_height_m`, since 4 points fit an exact-correspondence homography. It
validates the quad isn't degenerate; it says nothing about whether the
entered real-world dimensions are physically correct.

### Stopwatch ground truth and the back-solved calibration (Scenario B)

New clip, `Video_DTNTF_Kecepatan_std.mp4` — one motorcycle, re-encoded from
its original 1466x830 to 1464x828 to match the calibration resolution.
Stopwatch ground truth: 25m / 5.24s = 17.18 km/h.

First pipeline run (new calibration points, `world_height_m=25.0`
untouched): **33.79 km/h — 2.4x too fast.** Investigated with a new
diagnostic, `scripts/debug_track_crossing.py` (calls the real, unmodified
`crosses_line()`/`crosses_line_carrying_forward()`/`SpeedEstimator` on the
track's actual trajectory, prints every frame's ground-contact point and
crossing decision, dumps annotated JPEGs) — crossing detection confirmed
correct, no bug found; the "40 vs 17 km/h" gap was diagnosed as GIGO
(`world_height_m=25.0` no longer describing this quad's real length),
not a code defect.

Back-solved `world_height_m` from the single stopwatch pass:
`correction = 17.18 / 33.7909 = 0.508421`, `world_height_m = 25.0 * 0.508421
= 12.7105`, `zone_distance_m = 6.8402`. **This is circular for that one
pass by construction** — solving for the unknown distance using the known
speed and the pipeline's own elapsed time guarantees the corrected pipeline
reads ~17.18 km/h afterward; it is not independent confirmation the
calibration is now correct. Documented directly in
`configs/cameras/dtntf.json` (`calibration_status`, `calibration_method`,
`calibration_notes` fields) and in `docs/accuracy_report.md`. Re-running
`Video_DTNTF_2.mp4`'s 5 other vehicles under the corrected calibration moved
every single speed by the same ~0.506–0.510x factor — confirms this is one
shared rescale, not 5 independent validations.

### Manual frame-counting ground truth (Scenario C) and `evaluate_accuracy.py`

Built `scripts/manual_ground_truth.py`: shows the raw video only (no
detection overlay, so a human's judgement isn't biased by what the
pipeline thinks), draws the config's actual entry/exit lines, frame-by-frame
navigation (`d`/`a`/`w`/`s`/`j`), `1`/`2` to mark entry/exit,
`c` to toggle class, `n`/`q` to finalize. Used to independently re-mark, by
eye, all 5 vehicles that completed the pipeline's zone in
`Video_DTNTF_2.mp4` → `outputs/ground_truth/Video_DTNTF_2_manual_ground_truth.csv`.

Built `scripts/evaluate_accuracy.py` (PRD §17): matches ground-truth
vehicles to pipeline tracks by **entry/exit frame-range overlap**
(intersection/union ≥ 0.5), not `track_id` — the two use unrelated
numbering schemes (a human's count order vs. ByteTrack's own IDs). All 5/5
matched (lowest overlap 0.718).

**Results (n=5): MAE 0.9975 km/h, MAPE 9.45%, RMSE 1.8278 km/h, bias
+0.7419 km/h.** Per class: car (n=2) MAE 0.48, MAPE 4.01%, bias −0.16;
motorcycle (n=3) MAE 1.34, **MAPE 13.07%**, bias +1.34. The motorcycle class
alone exceeds the 12% MAPE gate even though the blended overall figure
(9.45%) doesn't — exactly the failure mode PRD §17.3/§21 warns about
("a single blended accuracy number is close to meaningless for this
product," motorcycles named a first-class accuracy target).

Note what Scenario C actually tests: since both the ground truth and the
pipeline use the *same* (unvalidated) `zone_distance_m`, this measures
**pipeline internal consistency** (does the algorithm's crossing frame agree
with a human's?) — not absolute real-world accuracy. A wrong distance
calibration would not show up here at all.

**Track 63 investigated (largest error, +4.02 km/h):** manual entry/exit
340/411 vs. pipeline 356/407 — entry 16 frames late, exit 4 frames early.
`crosses_line()`/`crosses_line_carrying_forward()` fired exactly once per
line (no double-count, no missed crossing — not a logic bug). Visual review
(`outputs/debug/dtntf2_track63_frames/frame_0340.jpg` through
`frame_0411.jpg`) shows a plausible cause: a human's holistic "vehicle
reached the line" judgement vs. the algorithm's strict test of one
box-derived ground-contact point (FR-11) against the same pixel line can
disagree by double-digit frames when the target is small and two
motorcycles are traveling close together (visible in these frames),
plausibly adding box jitter. Not confirmed against a second occurrence.

### Known limitations carried into M1

- **Calibration is tentative, not physically validated** — see
  "Calibration debt" below and `docs/accuracy_report.md`.
- n=5 (Scenario C) and n=1 (Scenario B) — far below PRD §17.1's minimum of
  25 GPS-logged passes across a speed range and both directions.
- Zone is now 6.8402m, shorter than M0.4's already-short 12.9784m —
  re-derived worst-case timing-quantisation error is **~9.5% at 20 km/h**,
  larger than the 12% MAPE gate on its own before any other error source.
- Motorcycle-class MAPE (13.07%) exceeds the 12% gate on its own, masked by
  the passing blended/overall figure.
- Track 63's 16-frame entry-crossing disagreement has a plausible but
  unconfirmed cause (see above) — not checked for recurrence on other
  tracks/videos.
- Carried forward, still unresolved (see CLAUDE.md "Known issues" and M0.3/
  M0.4 sections below): fragmentation-type ID switches, brute-force
  ghost-track filtering, classification instability, no observed `keluar`
  traffic.

### Calibration debt

**UPDATE (2026-09-21): Steps 1–2 below are now DONE.** See the
"Calibration update — physical distance remeasurement (2026-09-21)"
section at the top of this file. `world_height_m` is now 26.25m
(physically measured), replacing the 12.7105m back-solved value.

~~**The DTNTF calibration is currently TENTATIVE.** `world_height_m=12.7105`
was back-solved from one stopwatch ground-truth pass (Scenario B above),
not physically measured. Every speed number produced by this calibration —
including the M0.5 metrics that technically pass the PRD §20 hard gate —
inherits that uncertainty.~~

Before deployment or any accuracy claim to a customer:

1. ~~Physically measure, with a tape or wheel, the real-world distance
   between the calibration quad's P1-P2 edge and P4-P3 edge~~ — **DONE**
   (26.25m, 2026-09-21).
2. ~~Replace the back-solved `world_height_m` with that measured value~~
   — **DONE** (26.25m replaces 12.7105m).
3. Collect at least 10 ground-truth passes with a GPS logger, across a
   speed range, in both directions (PRD §17.1's actual protocol, not the
   stopwatch fallback used here).
4. Re-run `evaluate_accuracy.py` against that independent ground truth
   before quoting any MAE/MAPE/bias figure externally.

## M0.4 — calibration and line-crossing speed estimation (2026-09-08)

### FR-06 (homography) and FR-08 (measurement zone): three calibration iterations

The DTNTF camera (`Video_DTNTF_2.mp4`, 1464x828, standardized to this
resolution mid-M0.4 — see below) needed three calibration attempts before
producing a usable entry line, each for a different reason:

1. **`Video_DTNTF.mp4` (old, 1464x550, now archived — not used for
   development past this point).** Entry line sat at the very top of the
   frame (the calibration quad's own far edge). `scripts/run_speed.py`
   showed 6 of 9 entered vehicles (67%) timing out before the exit line.
2. **`Video_DTNTF_2.mp4` (1464x828), first attempt.** Quad geometrically
   correct — margins confirmed, transverse to the road, confirmed by visual
   review — but the *same* failure recurred: 0 of 8 entered vehicles
   completed. A frame-by-frame diagnostic (`crosses_line()` called directly
   on real tracked trajectories, plus a raw YOLO pass at the 0.10 confidence
   floor) proved the entry line sat outside YOLO's actual detection range in
   this wider FOV: every real vehicle's first-ever tracked point was already
   past the entry line. Confirmed this was a detector/FOV limitation, not a
   `crosses_line()` bug, by replaying real consecutive-frame pairs through
   it directly and getting the mathematically correct `False` every time.
   Debug visualization: `outputs/debug/crossing_debug.jpg`.
3. **Entry line repositioned from real data.** Moved off the quad's far
   edge (`P1->P2`) to a new line derived from the 6 confirmed real
   vehicles' first-detected `y` positions (mean ≈281px, +35px stabilization
   margin → y=316), with both endpoints placed on the *already-confirmed*
   quad's own left/right edges (interpolated at that y, not re-clicked).
   The quadrilateral (`image_points`) itself was never changed across any
   of this — only `entry_line`.

**Reprojection error: 0.000000px** on all 4 quadrilateral points throughout
(the quad was never touched). **Zone distance: 12.9784m**, computed via
homography (`vision/calibration/homography.py::compute_zone_distance`), not
equal to `world_height_m` (25.0m) since the entry line no longer coincides
with the quad's far edge — recorded with a `zone_distance_note` field in
`configs/cameras/dtntf.json` explaining why.

Zone length is short of PRD §8.4's recommended 20-30m, because of the
detector blind spot at the far end of this camera's FOV, not a calibration
choice. Recomputing PRD §8.4's worst-case timing-error method directly from
this system's actual measured fps (29.583333, not the 15fps PRD's own table
implies) and the actual 12.9784m zone: **~2.9% at 40 km/h** (1.82% at the
observed mean of 25.1 km/h, 2.44% at the observed max of 33.7 km/h) — a
naive length-only rescaling of PRD's own 10m/40km/h row would suggest 5.7%,
but that assumes PRD's implicit 15fps reference camera, and this camera
runs at roughly double that, which roughly halves the real per-frame
timing uncertainty. Still worth a longer zone in a future recalibration
once the detector's blind spot is addressed separately (e.g. tuned
confidence thresholds for distant/small objects, or a camera
position/zoom change) — accepted for M0.4, not treated as fixed.

### FR-12 bug fix: `crosses_line()` on-the-line edge case

`crosses_line()`'s original design deliberately treats a point landing
exactly on the line (`side == 0`) as "not crossing," needed to correctly
reject a vehicle moving *along* the line rather than through it. This has a
real failure mode: if a track's sampled trajectory lands exactly on the
line for one frame, the true crossing gets split into `(before, on-line)`
and `(on-line, after)` pairs, and *neither* resolves as a crossing under
the original 2-point-only contract — silently losing 2 of 6 real
completions in the calibration-3 run above (tracks 42 and 166).

Fixed by adding `crosses_line_carrying_forward()`
(`vision/speed/line_crossing.py`): tracks a per-line "last unambiguous
reference point" that is not advanced past an on-the-line point, so the
crossing test compares against the true last-known side regardless of how
many consecutive frames sit on the line. `crosses_line()` itself is
unchanged (still correct, still tested standalone) — `SpeedEstimator` now
keeps two of these reference points per pending track
(`entry_reference_point`, `exit_reference_point`) instead of one shared
`prev_point`. Tested in
`tests/unit/test_line_crossing.py::TestCrossesLineCarryingForward` (3/3
pass): on-line-then-opposite-side detects a crossing, on-line-then-same-side
does not, multiple consecutive on-line points are handled without crashing
or resolving early. Full suite after the fix: 25/25 pass.

### Speed results (`Video_DTNTF_2.mp4`, `scripts/run_speed.py`)

| | |
|---|---|
| Vehicles completed the zone | 5 / 6 real vehicles identified in diagnosis (83%) |
| Speed range | 20.0 - 33.7 km/h |
| Mean / median | 25.1 / 24.2 km/h |
| Implausible (FR-12, 3-150 km/h window) | 0 |
| Direction | 5 `masuk`, 0 `keluar` |

All plausible for a residential/campus road with visible speed bumps. The
33.7 km/h motorcycle exceeds the configured `speed_limit_kmh: 30` but is
still well inside FR-12's plausibility window — overspeed *flagging* is
FR-15 (M1), not built yet, so this is recorded, not flagged.
`outputs/speed_records/dtntf_speeds.csv` columns: `track_id,
vehicle_class, speed_kmh, direction, entry_frame, exit_frame,
elapsed_seconds, zone_distance_m, quality_flag`.

### Ghost-track filtering

27 of 33 tracked objects in `Video_DTNTF_2.mp4` were static/parked
motorcycles or flicker artifacts sitting near the entry line's earlier
(rejected) position — none moved more than ~40px over their tracked
lifetime, vs. 700+ px for a real vehicle traversal.
`vision.config.MIN_TRACK_DISPLACEMENT_PX = 100` +
`vision.tracking.tracker.track_displacement()` filter these out in a
pre-pass (`scripts/run_speed.py::find_ghost_track_ids`) before they ever
reach `SpeedEstimator`, preventing false entry crossings. This pre-pass
doubles per-video processing time (one tracking-only pass, one full pass)
— accepted for now, not optimized.

### Known limitations carried into M0.5

- **Track 76 lost to tracking fragmentation** before reaching the exit
  line (last seen frame 409, mid-zone) — the same class of ID-fragmentation
  issue documented in M0.3 (`ID 11 -> 19` in `video1_dev.mp4`), now
  confirmed on a second video. Not fixed this milestone (explicitly
  deferred, not a crossing-logic issue).
- **Ghost-track filtering is brute-force**: a fixed 100px total-displacement
  threshold, derived from this one video's data, not a principled model of
  "parked vs. moving." Works here; may need tuning per camera/footage.
- **No `keluar` (outbound) vehicles observed** in this clip — direction
  handling (`direction_b`, exit-then-entry) is unit-tested but has zero
  real-world completions to confirm against. A traffic-pattern property of
  this specific clip, not a code gap.
- **No ground-truth speed measurements yet** (GPS or stopwatch) — every
  number above is "plausible," not "validated." M0.5's job.
- **Zone length (12.98m) is short of PRD §8.4's 20-30m recommendation**,
  due to the detector's blind spot at the far end of this camera's FOV (see
  above) — accepted for M0.4, should be revisited before this becomes a
  production calibration.

## M0.2 — confidence-distribution review (2026-09-04)

Visual review of the annotated M0.2 output on `video1_dev.mp4` found false
positives. Before changing any threshold, `scripts/analyze_detections.py` was
built to measure the per-class confidence distribution and export the
lowest-confidence crops of each class for manual inspection.

**Scope dikurangi ke car dan motorcycle saja berdasarkan review M0.2. Bus dan
truck di-disable karena dominan misklasifikasi di footage ini. Bisa di-enable
kembali per deployment jika footage-nya mendukung.**

This is a deviation from PRD.md FR-09, which names all four COCO vehicle
classes (car, motorcycle, bus, truck). The deviation is scoped to this
footage, not the product design — `bus` and `truck` remain defined in COCO
and can be re-enabled in `vision/config.py` for a camera/deployment where the
footage supports them.

Follow-up findings from the crop review:

- `car` and `motorcycle` confidence distributions differ enough in this
  footage that a single global threshold either let through false positives
  or cut real detections. Per-class thresholds were introduced instead:
  `vision/config.py::CLASS_CONFIDENCE_THRESHOLDS = {2: 0.20, 3: 0.12}`.
  YOLO's own `conf=` filter is set to `YOLO_RAW_CONFIDENCE = 0.10` (below both
  values), so the per-class filter in `vision/detection/detector.py` sees
  every candidate detection before deciding.
- `bus` and `truck` detections in this footage never exceeded ~0.47
  confidence and were visually misclassifications on review (see the low
  min/mean/max in the before/after data below).

### Before vs after (video1_dev.mp4, 754 frames)

Detection counts, `scripts/analyze_detections.py`:

| Class | Before (conf ≥ 0.1, 4 classes) | After (CLASS_CONFIDENCE_THRESHOLDS, 2 classes) |
|---|---|---|
| car | 3333 | 1853 |
| motorcycle | 1903 | 1666 |
| bus | 4 | disabled |
| truck | 74 | disabled |

Processing FPS (`scripts/run_offline.py`, same video, detection + annotate +
write): 24.10 FPS after the change. A direct detection-only benchmark at the
old settings (conf=0.4, 4 classes) measured 26.38 FPS vs 28.03 FPS at the new
settings (per-class thresholds, 2 classes) — no meaningful regression; the
small gain is consistent with NMS having fewer candidate classes to resolve.
Confidence filtering happens after YOLO's forward pass, so it was never
expected to change inference cost.

Confirmed example (frame 530): the old pipeline labelled a black hatchback
`truck 0.47` — a genuine misclassification, not a real truck. The new
pipeline correctly labels the same vehicle `car 0.38`. Frames 529-531, 539,
552-553 all showed the same `truck` misclassification in the old output at
conf 0.42-0.47 and are gone in `video1_dev_annotated_v2.mp4`.

**Known residual limitation:** a low-confidence `car` false positive
(`car 0.28`) still appears in that same frame on what looks like a road
marking or distant background object, not a vehicle. `CLASS_CONFIDENCE_THRESHOLDS`
reduces false positives, it does not eliminate them — worth another
confidence-distribution pass if this recurs often once tracking (M0.3) makes
it easier to tell a one-frame flicker from a real object.

## M0.3 — ByteTrack tracking verification (2026-09-04)

### FR-10 (multi-object tracking) and FR-11 (ground-contact point)

- **FR-11 — PASS.** `ground_contact_point()` in `vision/tracking/tracker.py`
  returns `(x_center, y_bottom)`, not the box centroid. Unit-tested in
  `tests/unit/test_ground_contact.py` (4/4 pass): the literal box-to-point
  case, two frame-boundary edge cases, and a property test asserting
  `ground_contact_y > centroid_y` for every box with positive height — the
  case that would catch a regression back to a centroid calculation.
- **FR-10 — conditional pass.** The PRD §20 spot-check ("pick one vehicle,
  follow its ID entry to exit, no switch") holds: `ID 1` and `ID 2` (a car
  and a background car) tracked continuously with zero switches across a
  90-frame verification segment (frames 388-477), confirmed by visual
  inspection of the annotated frames. See "Known limitations" below for the
  caveat found in the same review.

### Tracker

`vision/tracking/tracker.py::VehicleTracker` wraps `model.track()` with
`tracker="bytetrack.yaml"` and `persist=True`. **No parameters changed from
Ultralytics' stock ByteTrack config** — `track_buffer`, `match_thresh`,
`track_high_thresh`, `track_low_thresh` are all at their defaults. Per-class
confidence filtering (`CLASS_CONFIDENCE_THRESHOLDS`, above) is re-applied
after tracking, same as detection — tracking does not bypass it.

### Scale of verification

Full-video audit (`scripts/audit_tracking.py`, `video1_dev.mp4`, 754 frames):

- **70 unique track IDs** assigned across the video.
- **0 ground-contact-point-jump flags** (the heuristic aimed at "ID suddenly
  attached to a different vehicle's position") — none fired, out of 70
  tracks and 16 total flags raised.
- **1 confirmed ID switch, found by manual visual review, not by the
  automated audit:** `ID 11 -> ID 19` (a motorcyclist, frames ~398-405 in
  the 90-frame segment above). `ID 11` was mislabeled `car` at low
  confidence, lost, then reacquired two frames later as a new ID, correctly
  labeled `motorcycle`. This is a *fragmentation*-type switch (the ID number
  changes), which `audit_tracking.py`'s per-ID heuristics cannot detect by
  construction — they only compare a single ID's own history, and a
  fragmentation switch is by definition a break between two different ID
  numbers.
- **3 tracks flagged for a mid-track class change** (`51`, `399`, `421`):
  visually confirmed as classification instability on a *stable* track ID
  (flipping `car` <-> `motorcycle` frame to frame), not an ID switch. Does
  not affect speed estimation, since FR-12 keys off track ID continuity, not
  the class label. To be addressed with majority-vote classification over a
  track's history in a later milestone.
- **4 tracks flagged for a >60% box-area jump** (`126`, `188`, `292`,
  `310`): visually confirmed as vehicles approaching the camera (expected
  perspective growth as a vehicle gets closer), not ID switches.

### Processing FPS: tracking vs. detection-only

| Pipeline | video1_dev.mp4, 754 frames |
|---|---|
| M0.2 detection-only (`run_offline.py`, pre-tracking) | 24.10 FPS |
| M0.3 tracking (`run_offline.py`, detect+track+annotate+trail+write) | 24.17 FPS |

No measurable overhead from ByteTrack on this hardware — its Kalman-filter
prediction and IoU matching are negligible next to YOLO's own inference
cost.

### Known limitations

- **Fragmentation-type ID switches on low-confidence, small/distant
  motorcyclists** (the `ID 11 -> 19` case above). Not caught by the
  automated per-ID audit heuristics — only a manual, cross-ID visual review
  can find this class of switch.
- **Duplicate "ghost" tracks:** two overlapping IDs on the same physical
  rider observed simultaneously at frames ~429-432 (`IDs 19/27`) and
  ~460-470 (`IDs 45/57`), both near the motorcycle confidence floor (0.12).
- **High short-track noise:** in one full-video run, 31 of 70 tracks (44%)
  lasted fewer than 5 frames — consistent with the flicker/ghost pattern
  above rather than real vehicles.
- **Classification instability** on 3 tracks (car <-> motorcycle flips) —
  the track ID itself stays stable; only the class label wobbles.

### Verification tooling

- `scripts/test_tracking.py` — processes a fixed-length segment (default 90
  frames) and draws, per vehicle: a box and ID colored consistently per
  track ID, the class name, the ground-contact point, and a **fading
  tracking trail** (`vision.config.TRACKING_TRAIL_LENGTH = 30` recent
  ground-contact points, thin-to-thick, drawn under the box). The trail
  turns "is this ID stable?" into something visible at a glance: a smooth
  line means a clean track; a discontinuous jump would mean a swap-type
  switch. On this footage the trail's main signal turned out to be
  jitter/zigzag on the low-confidence duplicate-track cluster, rather than a
  dramatic cross-frame jump.
- `scripts/audit_tracking.py` — full-video, per-track statistics (first/last
  frame, frame count, gap count, class set, average box area) plus the
  three heuristic flags used above, narrowing 754 frames down to specific
  frame numbers worth a manual look instead of eyeballing the whole video.

### Conclusion

ByteTrack tracking is stable enough to proceed to M0.4. No tracker
parameter tuning was applied, and none is judged necessary right now. The
one confirmed fragmentation-type switch and the classification-flip tracks
are carried forward as known issues (see `CLAUDE.md`), not treated as
blockers — none of them affect the cars that make up most of this
footage's traffic, and none block building calibration/zone/line-crossing
logic, which is independent of this limitation.
