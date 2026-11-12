# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FR-22 lifecycle check:
20 start/stop cycles must leak no threads or file descriptors.

Runs the real FastAPI app in-process against the real DTNTF config, model,
and video file -- this is a slow integration test (~a couple of minutes),
not a unit test.
"""
import os
import threading
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app
from tests.auth_helpers import create_test_user, delete_test_user, login

CONFIG_PATH = "configs/cameras/dtntf.json"
CYCLE_COUNT = 20
RUNNING_WAIT_SECONDS = 2
# Generous margin over CVWorker.stop()'s own 5s join timeout -- this bounds
# the test's patience, not the worker's.
STOP_MUST_RETURN_WITHIN_SECONDS = 10


def _open_fd_count() -> int:
    return len(os.listdir(f"/proc/{os.getpid()}/fd"))


def _warm_up(client: TestClient) -> None:
    """Starlette/AnyIO lazily spins up its own reusable worker thread (used
    to run our synchronous route handlers off the event loop) the first
    time any request is dispatched -- confirmed by inspecting
    threading.enumerate() before/after a plain GET /api/health. That thread
    is framework-owned, created once, and reused forever after; it must be
    accounted for before baseline_threads is captured, or every test would
    see a false +1 that has nothing to do with CVWorker."""
    client.get("/api/health")


_VIDEO = Path(__file__).resolve().parents[2] / "datasets/videos/Video_DTNTF_2.mp4"
_NEEDS_VIDEO = unittest.skipUnless(_VIDEO.exists(), "test footage datasets/videos/Video_DTNTF_2.mp4 is not in the repository (videos are never committed)")


class TestLifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.user_id = create_test_user()

    @classmethod
    def tearDownClass(cls):
        delete_test_user(cls.user_id)

    def setUp(self):
        # We need a camera and calibration in the DB before testing start/stop
        with TestClient(app) as client:
            _warm_up(client)
            login(client)

            # 1. Create a Camera
            cam_resp = client.post("/api/cameras", json={
                "name": "Test DTNTF",
                "source_type": "file",
                "source_url": "datasets/videos/Video_DTNTF_2.mp4",
                "speed_limit_kmh": 30,
                "direction_a_label": "masuk",
                "direction_b_label": "keluar"
            })
            self.assertEqual(cam_resp.status_code, 200, cam_resp.text)
            self.camera_id = cam_resp.json()["id"]
            
            # 2. Load the actual config and create a Calibration
            import json
            with open(CONFIG_PATH, "r") as f:
                config = json.load(f)
            
            calib = config["calibration"]
            calib_resp = client.post(f"/api/cameras/{self.camera_id}/calibrations", json={
                "image_points": calib["image_points"],
                "world_width_m": calib["world_width_m"],
                "world_height_m": calib["world_height_m"],
                "entry_line": calib["entry_line"],
                "exit_line": calib["exit_line"]
            })
            self.assertEqual(calib_resp.status_code, 200, calib_resp.text)

    def tearDown(self):
        # Soft-delete (FR-03) so the next test's setUp can reuse the same
        # camera name -- uniqueness is only enforced among non-deleted rows.
        with TestClient(app) as client:
            login(client)
            client.delete(f"/api/cameras/{self.camera_id}")

    @_NEEDS_VIDEO
    def test_20_start_stop_cycles_leak_no_threads_or_fds(self) -> None:
        with TestClient(app) as client:
            # Each `with TestClient(app)` block owns its own AnyIO portal and
            # lazily-created worker thread -- warming up setUp's client does
            # not warm up this one, since it is a separate portal instance.
            _warm_up(client)
            login(client)
            baseline_threads = threading.active_count()
            baseline_fds = _open_fd_count()

            cycle_durations: list[float] = []
            for cycle in range(CYCLE_COUNT):
                cycle_start = time.perf_counter()

                start_response = client.post("/api/cameras/start", json={"camera_id": self.camera_id})
                self.assertEqual(
                    start_response.status_code, 200,
                    msg=f"cycle {cycle}: start failed: {start_response.text}",
                )

                time.sleep(RUNNING_WAIT_SECONDS)

                status_response = client.get("/api/cameras/status")
                self.assertEqual(status_response.status_code, 200)
                self.assertEqual(
                    status_response.json()["status"], "running",
                    msg=f"cycle {cycle}: expected running, got {status_response.json()!r}",
                )

                stop_response = client.post("/api/cameras/stop")
                self.assertEqual(
                    stop_response.status_code, 200,
                    msg=f"cycle {cycle}: stop failed: {stop_response.text}",
                )

                status_response = client.get("/api/cameras/status")
                self.assertEqual(status_response.status_code, 200)
                self.assertIn(
                    status_response.json()["status"], ("stopped", "no_camera"),
                    msg=f"cycle {cycle}: expected stopped/no_camera, got {status_response.json()!r}",
                )

                cycle_durations.append(time.perf_counter() - cycle_start)

            threads_after = threading.active_count()
            fds_after = _open_fd_count()

            self.assertEqual(
                threads_after, baseline_threads,
                msg=(
                    f"thread count grew from {baseline_threads} to {threads_after} over "
                    f"{CYCLE_COUNT} cycles -- CVWorker is leaking threads"
                ),
            )
            # Small slack: the test client's own transport can hold a couple
            # of transient descriptors that aren't part of what CVWorker owns.
            self.assertLessEqual(
                fds_after, baseline_fds + 2,
                msg=(
                    f"file descriptor count grew from {baseline_fds} to {fds_after} over "
                    f"{CYCLE_COUNT} cycles -- CVWorker is leaking capture handles"
                ),
            )

            # "Total time is reasonable (not accumulating)": every cycle
            # reloads the YOLO model from scratch (start_camera() makes a
            # fresh CVWorker each time), so absolute per-cycle time is
            # dominated by that fixed cost -- a real leak would show up as a
            # clear upward trend across cycles, not as roughly-flat timing.
            first_few_avg = sum(cycle_durations[:5]) / 5
            last_few_avg = sum(cycle_durations[-5:]) / 5
            self.assertLessEqual(
                last_few_avg, first_few_avg * 1.5,
                msg=(
                    f"cycle time is growing: first 5 cycles averaged {first_few_avg:.2f}s, "
                    f"last 5 averaged {last_few_avg:.2f}s (durations: {cycle_durations})"
                ),
            )

    def test_rapid_start_then_immediate_stop(self) -> None:
        """start immediately followed by stop, no wait at all -- the worker
        thread is almost certainly still loading the YOLO model when stop()
        is called. Must not crash or leave a zombie thread."""
        with TestClient(app) as client:
            _warm_up(client)
            login(client)
            baseline_threads = threading.active_count()

            start_response = client.post("/api/cameras/start", json={"camera_id": self.camera_id})
            self.assertEqual(start_response.status_code, 200)

            stop_started_at = time.perf_counter()
            stop_response = client.post("/api/cameras/stop")
            stop_elapsed = time.perf_counter() - stop_started_at

            self.assertEqual(stop_response.status_code, 200)
            self.assertLess(
                stop_elapsed, STOP_MUST_RETURN_WITHIN_SECONDS,
                msg="stop() took too long to return -- possible hang joining the worker thread",
            )

            status_response = client.get("/api/cameras/status")
            self.assertIn(status_response.json()["status"], ("stopped", "no_camera"))

            self.assertEqual(
                threading.active_count(), baseline_threads,
                msg="a rapid start-then-stop left a zombie thread behind",
            )

    def test_double_stop_is_idempotent(self) -> None:
        """Stopping when already stopped must return 200, not crash."""
        with TestClient(app) as client:
            login(client)
            first_stop = client.post("/api/cameras/stop")
            self.assertEqual(first_stop.status_code, 200)
            self.assertEqual(first_stop.json(), {"status": "stopped"})

            second_stop = client.post("/api/cameras/stop")
            self.assertEqual(second_stop.status_code, 200)
            self.assertEqual(second_stop.json(), {"status": "stopped"})


if __name__ == "__main__":
    unittest.main()
