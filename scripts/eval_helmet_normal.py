# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Helmet test layer C2: false alarms per hour on normal traffic.

docs/rencana_pengujian_helm.md §3.3 / §8. Runs the production HelmetDetector
(same model, zones, thresholds, stride) over every finished video in a folder
of normal exports, and writes every alarm it raises -- with its evidence
crops -- for a person to review. Nothing goes to the app database.

Resumable: a video already in results.jsonl is skipped, and a video stopped
halfway resumes from its last finished 5-minute segment (Ctrl+C is safe), so
new exports can be dropped into the folder and the script re-run. Unfinished
downloads (*.crdownload) and portals whose zones don't match are skipped.

    python scripts/eval_helmet_normal.py "../SHE/exports/uji_normal"
    python scripts/eval_helmet_normal.py "../SHE/exports/uji_normal" --summary   # report only

Output (outside the repo, it contains faces):
    ~/.smart-cctv-monitor/eval_helmet/<folder>/results.jsonl   one line per video
    ~/.smart-cctv-monitor/eval_helmet/<folder>/alarms/          head/subject/context JPEGs
    ~/.smart-cctv-monitor/eval_helmet/<folder>/review.csv       fill in the "verdict" column
"""
import argparse
import csv
import datetime
import json
import math
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import cv2  # noqa: E402

from backend.app.services.recording_name import LOCAL_TZ, RecordingNameError, anchored_start_utc  # noqa: E402
from vision.config import HELMET_FRAME_STRIDE  # noqa: E402
from vision.helmet.detector import HelmetDetector  # noqa: E402
from vision.helmet.zones import ZoneFrameSizeError, check_frame_size, load_portal_zones  # noqa: E402
from vision.video.capture import VideoFileCapture, VideoOpenError  # noqa: E402

MODEL = REPO_ROOT / "models" / "helm-v1.pt"
OUT_ROOT = Path.home() / ".smart-cctv-monitor" / "eval_helmet"
VIDEO_EXT = (".mp4", ".mkv", ".mov")
# A file still being copied in can already carry its final .mp4 name; only
# take files that have not changed for this long.
SETTLE_SECONDS = 120
REVIEW_FIELDS = ["video", "alarm", "time_wib", "lane", "role", "conf", "vote", "n_frames", "head", "verdict", "note"]

def portal_of(name: str) -> str | None:
    if "Keluar" in name or name.startswith("KEL"):
        return "KEL"
    if "Masuk" in name or name.startswith("MSK"):
        return "MSK"
    return None

def crop(frame, box, pad):
    x1, y1, x2, y2 = (int(v) for v in box)
    h, w = frame.shape[:2]
    return frame[max(0, y1 - pad):min(h, y2 + pad), max(0, x1 - pad):min(w, x2 + pad)]

# Resume (docs/rencana_pengujian_helm.md §10): a video is processed in
# segments; each finished segment is saved, so a stop loses at most the
# segment in progress. Each segment reads OVERLAP_SECONDS past both its edges
# so a rider crossing a boundary is judged on a whole passage, and keeps only
# the alarms whose evidence frame falls inside it -- one owner per alarm.
# ponytail: a rider whose two judgements pick evidence frames on opposite
# sides of a boundary would be counted twice; with 5-min segments and ~10 s
# passages that is rare. Upgrade path: dedup alarms by (lane, time) at the end.
SEGMENT_SECONDS = 300
OVERLAP_SECONDS = 15

def _segment(video: Path, zones, fps: float, n_total: int, first: int, last: int, start, alarm_dir: Path) -> list[dict]:
    """Alarms whose evidence frame is in [first, last). Frame numbers are
    1-based, the same convention as HelmetWorker."""
    lo = max(1, first - int(OVERLAP_SECONDS * fps))
    hi = min(n_total, last + int(OVERLAP_SECONDS * fps))
    cap = VideoFileCapture(video)
    cap.seek(lo - 1)
    detector = HelmetDetector(MODEL, zones)
    violations = []
    for i in range(lo, hi + 1):
        frame = cap.read()
        if frame is None:
            break
        if i % HELMET_FRAME_STRIDE:
            continue
        violations += detector.process(frame, i)[0]
    violations += detector.flush()
    cap.release()

    stem = video.stem.replace(" ", "_").replace(",", "")
    alarms = []
    for v in violations:
        if not first <= v.frame_index < last:
            continue
        base = alarm_dir / f"{stem}_f{v.frame_index}"
        cv2.imwrite(f"{base}_head.jpg", crop(v.frame, v.head_box, 20))
        cv2.imwrite(f"{base}_subject.jpg", crop(v.frame, v.moto_box, 120))
        ctx = v.frame.copy()
        x1, y1, x2, y2 = (int(c) for c in v.head_box)
        cv2.rectangle(ctx, (x1, y1), (x2, y2), (0, 0, 255), 6)
        cv2.imwrite(f"{base}_context.jpg", cv2.resize(ctx, (1920, 1080)))
        at = start + datetime.timedelta(seconds=v.frame_index / fps) if start else None
        alarms.append({
            "frame": v.frame_index, "lane": v.lane, "role": v.role,
            "conf": round(v.confidence, 3), "vote": round(v.vote_ratio, 3), "n_frames": v.n_frames,
            "time_wib": at.replace(tzinfo=datetime.timezone.utc).astimezone(LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S") if at else "",
            "head": f"{base.name}_head.jpg",
        })
    return alarms

def process(video: Path, out: Path) -> dict:
    portal = portal_of(video.name)
    rec = {"video": video.name, "portal": portal, "alarms": []}
    if portal is None:
        return rec | {"status": "skipped", "reason": "portal not in file name"}
    zones = load_portal_zones(portal)
    cap = VideoFileCapture(video)
    try:
        check_frame_size(zones, *cap.resolution)
    except ZoneFrameSizeError as e:
        cap.release()
        return rec | {"status": "skipped", "reason": str(e)}
    fps, n_total = cap.fps, cap.frame_count
    cap.release()
    try:
        start = anchored_start_utc(video.name, n_total / fps if fps else 0)
    except RecordingNameError:
        start = None

    alarm_dir = out / "alarms"
    alarm_dir.mkdir(parents=True, exist_ok=True)
    state_path = out / "partial" / f"{video.name}.json"
    state_path.parent.mkdir(exist_ok=True)
    state = json.loads(state_path.read_text()) if state_path.exists() else {"done": [], "alarms": [], "wall_s": 0.0}

    step = int(SEGMENT_SECONDS * fps)
    bounds = [(f, min(f + step, n_total + 1)) for f in range(1, n_total + 1, step)]
    if state["done"]:
        print(f"   lanjut: {len(state['done'])}/{len(bounds)} potongan sudah selesai", flush=True)
    for k, (first, last) in enumerate(bounds):
        if k in state["done"]:
            continue
        t0 = time.perf_counter()
        alarms = _segment(video, zones, fps, n_total, first, last, start, alarm_dir)
        state["alarms"] += alarms
        state["done"].append(k)
        state["wall_s"] += time.perf_counter() - t0
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state))
        tmp.replace(state_path)  # atomic: a stop mid-write never corrupts it
        print(f"   potongan {k + 1}/{len(bounds)} selesai ({len(alarms)} alarm, "
              f"{time.perf_counter() - t0:.0f} s)", flush=True)

    rec["alarms"] = [a | {"alarm": n} for n, a in enumerate(sorted(state["alarms"], key=lambda a: a["frame"]), 1)]
    state_path.unlink()
    duration = n_total / fps
    return rec | {"status": "done", "frames": n_total, "duration_s": round(duration, 1),
                  "wall_s": round(state["wall_s"], 1), "realtime_x": round(duration / state["wall_s"], 3)}

def poisson_upper_95(k: int) -> float:
    """Exact one-sided 95% upper bound for a Poisson count (chi-square via
    Wilson-Hilferty, accurate to well under 1% for these k)."""
    df = 2 * (k + 1)
    z = 1.6448536269514722
    return df * (1 - 2 / (9 * df) + z * math.sqrt(2 / (9 * df))) ** 3 / 2

def summary(out: Path) -> None:
    rows = [json.loads(l) for l in (out / "results.jsonl").read_text().splitlines() if l.strip()] if (out / "results.jsonl").exists() else []
    done = [r for r in rows if r["status"] == "done"]
    review = {}
    if (out / "review.csv").exists():
        with open(out / "review.csv") as f:
            review = {(r["video"], r["alarm"]): r for r in csv.DictReader(f)}

    with open(out / "review.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REVIEW_FIELDS)
        w.writeheader()
        for r in done:
            for a in r["alarms"]:
                old = review.get((r["video"], str(a["alarm"])), {})
                w.writerow({"video": r["video"], **{k: a[k] for k in REVIEW_FIELDS[1:9]},
                            "verdict": old.get("verdict", ""), "note": old.get("note", "")})

    print(f"\n=== C2 alarm palsu — {out.name} ===")
    for portal in ("KEL", "MSK"):
        p = [r for r in done if r["portal"] == portal]
        if not p:
            continue
        hours = sum(r["duration_s"] for r in p) / 3600
        alarms = [(r["video"], str(a["alarm"])) for r in p for a in r["alarms"]]
        verdicts = [review.get(k, {}).get("verdict", "").strip().lower() for k in alarms]
        fp = sum(v in ("palsu", "fp", "false") for v in verdicts)
        tp = sum(v in ("benar", "tp", "true") for v in verdicts)
        unreviewed = sum(v == "" for v in verdicts)
        wall = sum(r["wall_s"] for r in p) / 3600
        print(f"{portal}: {len(p)} video, {hours:.2f} jam rekaman ({wall:.1f} jam proses), {len(alarms)} alarm "
              f"-> {fp} palsu, {tp} pelanggar benar, {unreviewed} belum ditinjau")
        if hours > 0:
            k = fp if unreviewed == 0 else len(alarms)
            label = "palsu" if unreviewed == 0 else "alarm (anggap semua palsu sampai ditinjau)"
            print(f"     {k / hours:.2f} {label}/jam; batas atas 95% {poisson_upper_95(k) / hours:.2f}/jam "
                  f"(target <= 1/jam) -> {'LOLOS' if poisson_upper_95(k) / hours <= 1 else 'belum terbukti'}")
    skipped = [r for r in rows if r["status"] == "skipped"]
    for r in skipped:
        print(f"dilewati: {r['video']} -- {r['reason']}")
    print(f"Tinjau: {out / 'review.csv'} (isi kolom verdict: benar / palsu) dan {out / 'alarms'}")

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--summary", action="store_true", help="only print the report")
    args = parser.parse_args()

    out = OUT_ROOT / args.folder.resolve().name
    out.mkdir(parents=True, exist_ok=True)
    results = out / "results.jsonl"
    seen = {json.loads(l)["video"] for l in results.read_text().splitlines() if l.strip()} if results.exists() else set()

    if not args.summary:
        now = time.time()
        videos = sorted(p for p in args.folder.iterdir() if p.suffix.lower() in VIDEO_EXT and p.name not in seen
                        and now - p.stat().st_mtime > SETTLE_SECONDS)
        print(f"{len(videos)} video baru di {args.folder} ({len(seen)} sudah diproses)")
        for video in videos:
            print(f"-> {video.name}", flush=True)
            try:
                rec = process(video, out)
            except VideoOpenError as e:
                # Not recorded in results.jsonl, so it is retried next run --
                # usually a file whose index (moov) hasn't been written yet.
                print(f"   belum bisa dibuka, dicoba lagi nanti: {e}", flush=True)
                continue
            with open(results, "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(f"   {rec['status']}: {len(rec['alarms'])} alarm"
                  + (f", {rec['duration_s']:.0f} s rekaman dalam {rec['wall_s']:.0f} s" if rec["status"] == "done" else f" ({rec.get('reason')})"),
                  flush=True)
    summary(out)

if __name__ == "__main__":
    main()
