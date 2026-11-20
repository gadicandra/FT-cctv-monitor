# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Process every new video in the DISKA input folder once (PRD §6.10).

Same runner the admin UI's "Process DISKA folder" button uses, without the
web server -- for cron or a one-off run. Needs the DISKA_* environment
variables (docs/diska_batch_guide.md) and a calibrated speed camera.

    python scripts/run_diska_batch.py --camera-id 3
    python scripts/run_diska_batch.py --list         # show the folder, process nothing
"""
import argparse
import logging
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.services.diska_batch import DiskaBatchRunner  # noqa: E402
from backend.app.services.diska_client import DiskaClient, DiskaConfig, DiskaError  # noqa: E402
from backend.app.services.worker_manager import WorkerManager  # noqa: E402

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--camera-id", type=int, help="calibrated speed camera whose calibration to use")
    parser.add_argument("--list", action="store_true", help="list the input folder and exit")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        client = DiskaClient(DiskaConfig.from_env())
        if args.list:
            for video in client.list_videos(client.config.input_dir):
                print(f"{video.size / 1e6:9.1f} MB  {video.path.rsplit('/', 1)[-1]}")
            return
    except DiskaError as e:
        sys.exit(str(e))
    if args.camera_id is None:
        parser.error("--camera-id is required unless --list")

    runner = DiskaBatchRunner(WorkerManager(), client_factory=lambda: client)
    runner.start(args.camera_id)
    last = None
    try:
        while runner.is_running():
            s = runner.status()
            line = f"[{s['done']}/{s['total']}] {s['current'] or '-'} {s.get('frames_processed') or 0}/{s.get('frame_count') or 0} frames @ {s.get('fps') or 0} fps"
            if line != last:
                print(line, flush=True)
                last = line
            time.sleep(5)
    except KeyboardInterrupt:
        runner.stop()
    s = runner.status()
    print(f"{s['status']}: {s['done']}/{s['total']} video(s)" + (f" -- {s['error']}" if s["error"] else ""))
    sys.exit(1 if s["status"] == "error" else 0)

if __name__ == "__main__":
    main()
