# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""PRD §6.10 (FR-31-FR-35) pieces that need no network or model: recording
names, frame-size fit, the WebDAV listing parser, URL redaction, result
retention and the short-read rule."""
import datetime
import io
import unittest
import urllib.error

import numpy as np

from backend.app.services.diska_batch import build_results, delete_expired_results
from backend.app.services.diska_client import DiskaClient, DiskaConfig, DiskaError
from backend.app.services.recording_name import RecordingNameError, recording_start_utc
from backend.app.services.worker import CVWorker
from vision.video.capture import redact_url
from vision.video.resize import FrameSizeMismatchError, check_scalable, fit_frame

BASE = "https://diska.example/remote.php/dav/files/adi"
CONFIG = DiskaConfig(BASE, "adi", "s3cret pass/+", "Folder A/Video CCTV", "Folder A/Hasil Penangkapan")

def _propfind(entries) -> bytes:
    """entries: (href, is_dir, etag, size, modified)"""
    parts = ['<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">']
    for href, is_dir, etag, size, modified in entries:
        rtype = "<d:collection/>" if is_dir else ""
        parts.append(
            f"<d:response><d:href>{href}</d:href><d:propstat><d:prop>"
            f"<d:resourcetype>{rtype}</d:resourcetype><d:getetag>&quot;{etag}&quot;</d:getetag>"
            f"<d:getcontentlength>{size}</d:getcontentlength><d:getlastmodified>{modified}</d:getlastmodified>"
            "</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
        )
    return ("".join(parts) + "</d:multistatus>").encode()

class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

class FakeOpener:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, req, timeout=None):
        self.calls.append((req.get_method(), req.full_url))
        result = self.routes.get((req.get_method(), req.full_url), b"")
        if isinstance(result, int):
            raise urllib.error.HTTPError(req.full_url, result, "x", {}, None)
        return _Resp(result)

class TestRecordingName(unittest.TestCase):
    def test_agreed_name_is_wib(self):
        self.assertEqual(recording_start_utc("DTNTF_20261105_0700.mp4"), datetime.datetime(2026, 11, 5, 0, 0))

    def test_agreed_name_with_seconds(self):
        self.assertEqual(recording_start_utc("a/b/KEL_20261102_162030.mp4"), datetime.datetime(2026, 11, 2, 9, 20, 30))

    def test_protect_export_name(self):
        name = "Portal Masuk ERIC 11-4-2026, 07.00.00 GMT+7 - 11-4-2026, 07.01.59 GMT+7.mp4"
        self.assertEqual(recording_start_utc(name), datetime.datetime(2026, 11, 4, 0, 0))

    def test_no_time_is_rejected_not_guessed(self):
        with self.assertRaises(RecordingNameError):
            recording_start_utc("rekaman.mp4")
        with self.assertRaises(RecordingNameError):
            recording_start_utc("X_20261399_0700.mp4")

class TestFrameFit(unittest.TestCase):
    def test_4k_scales_to_720p(self):
        self.assertTrue(check_scalable((3840, 2160), (1280, 720)))
        self.assertEqual(fit_frame(np.zeros((2160, 3840, 3), np.uint8), (1280, 720)).shape, (720, 1280, 3))

    def test_same_size_needs_nothing(self):
        self.assertFalse(check_scalable((1280, 720), (1280, 720)))

    def test_other_aspect_or_smaller_is_rejected(self):
        with self.assertRaises(FrameSizeMismatchError):
            check_scalable((1920, 1200), (1280, 720))
        with self.assertRaises(FrameSizeMismatchError):
            check_scalable((640, 360), (1280, 720))

class TestDiskaClient(unittest.TestCase):
    def test_lists_videos_with_spaces_and_skips_the_folder_itself(self):
        folder = f"{BASE}/Folder%20A/Video%20CCTV/"
        body = _propfind([
            ("/remote.php/dav/files/adi/Folder%20A/Video%20CCTV/", True, "d", 0, "Thu, 05 Nov 2026 00:00:00 GMT"),
            ("/remote.php/dav/files/adi/Folder%20A/Video%20CCTV/B_20261105_0800.mp4", False, "e2", 20, "Thu, 05 Nov 2026 01:00:00 GMT"),
            ("/remote.php/dav/files/adi/Folder%20A/Video%20CCTV/A%20b%2C%20c.mp4", False, "e1", 10, "Thu, 05 Nov 2026 01:00:00 GMT"),
            ("/remote.php/dav/files/adi/Folder%20A/Video%20CCTV/notes.txt", False, "e3", 1, "Thu, 05 Nov 2026 01:00:00 GMT"),
        ])
        client = DiskaClient(CONFIG, opener=FakeOpener({("PROPFIND", folder): body}))
        videos = client.list_videos(CONFIG.input_dir)
        self.assertEqual([v.path for v in videos], ["Folder A/Video CCTV/A b, c.mp4", "Folder A/Video CCTV/B_20261105_0800.mp4"])
        self.assertEqual(videos[0].etag, "e1")

    def test_stream_url_percent_encodes_credentials(self):
        url = DiskaClient(CONFIG).stream_url("Folder A/x.mp4")
        self.assertEqual(url, "https://adi:s3cret%20pass%2F%2B@diska.example/remote.php/dav/files/adi/Folder%20A/x.mp4")

    def test_redaction_drops_credentials_and_folders(self):
        url = DiskaClient(CONFIG).stream_url("Folder A/Video CCTV/x.mp4")
        self.assertEqual(redact_url(url), "diska.example/.../x.mp4")
        self.assertNotIn("s3cret", redact_url(url))

    def test_http_error_message_has_no_url_or_password(self):
        client = DiskaClient(CONFIG, opener=FakeOpener({("PROPFIND", f"{BASE}/Folder%20A/Video%20CCTV/"): 401}))
        with self.assertRaises(DiskaError) as ctx:
            client.list_videos(CONFIG.input_dir)
        self.assertIn("HTTP 401", str(ctx.exception))
        self.assertNotIn("s3cret", str(ctx.exception))
        self.assertNotIn("https://", str(ctx.exception))

    def test_upload_creates_the_folder_first(self):
        opener = FakeOpener({("MKCOL", f"{BASE}/Out/2026-11-05/"): 405})
        DiskaClient(CONFIG, opener=opener).upload("Out/2026-11-05/a.xlsx", b"x", "application/octet-stream")
        self.assertEqual([m for m, _ in opener.calls], ["MKCOL", "PUT"])

class TestResultRetention(unittest.TestCase):
    def test_only_old_dated_folders_are_deleted(self):
        out = f"{BASE}/Folder%20A/Hasil%20Penangkapan/"
        p = "/remote.php/dav/files/adi/Folder%20A/Hasil%20Penangkapan/"
        body = _propfind([
            (p, True, "d", 0, "Thu, 05 Nov 2026 00:00:00 GMT"),
            (p + "2026-09-01/", True, "a", 0, "Thu, 05 Nov 2026 00:00:00 GMT"),
            (p + "2026-09-10/", True, "b", 0, "Thu, 05 Nov 2026 00:00:00 GMT"),
            (p + "Catatan%20SHE/", True, "c", 0, "Thu, 05 Nov 2026 00:00:00 GMT"),
        ])
        opener = FakeOpener({("PROPFIND", out): body})
        deleted = delete_expired_results(DiskaClient(CONFIG, opener=opener), 60, today=datetime.date(2026, 11, 5))
        self.assertEqual(deleted, 1)  # 2026-09-01 is 65 days old; 2026-09-10 is 56
        self.assertIn(("DELETE", f"{BASE}/Folder%20A/Hasil%20Penangkapan/2026-09-01/"), opener.calls)

class TestResults(unittest.TestCase):
    def test_no_violations_still_writes_a_sheet(self):
        xlsx, photos = build_results([], "DTNTF", "x.mp4")
        self.assertTrue(xlsx.startswith(b"PK"))
        self.assertIsNone(photos)

class _FakeCapture:
    is_url = True
    frame_count = 1000

class TestShortRead(unittest.TestCase):
    def _finish(self, frames_read):
        worker = CVWorker({"calibration": {}})
        worker._status = "running"
        worker._finish_file(_FakeCapture(), frames_read)
        return worker.get_status()

    def test_cut_off_remote_video_is_an_error(self):
        status = self._finish(500)
        self.assertEqual(status["status"], "error")
        self.assertFalse(status["completed"])

    def test_last_few_frames_missing_is_still_complete(self):
        self.assertTrue(self._finish(990)["completed"])

if __name__ == "__main__":
    unittest.main()

class TestProtectPreRoll(unittest.TestCase):
    """Measured on the two SHE exports: frame 0's burned-in clock vs. the
    name. The end time + real duration lands on that clock to the second."""

    KEL = "Portal Keluar Pos Induk 11-2-2026, 16.20.00 GMT+7 - 11-2-2026, 16.20.59 GMT+7.mp4"
    MSK = "Portal Masuk ERIC 11-4-2026, 07.00.00 GMT+7 - 11-4-2026, 07.01.59 GMT+7.mp4"

    def test_anchors_on_end_time(self):
        from backend.app.services.recording_name import anchored_start_utc
        kel = anchored_start_utc(self.KEL, 1516 / 24)   # frame 0 shows 16:19:56 WIB
        msk = anchored_start_utc(self.MSK, 2993 / 24)   # frame 0 shows 06:59:55 WIB
        self.assertEqual(kel.replace(microsecond=0), datetime.datetime(2026, 11, 2, 9, 19, 56))
        self.assertEqual(msk.replace(microsecond=0), datetime.datetime(2026, 11, 3, 23, 59, 55))

    def test_agreed_name_has_no_end_and_keeps_its_start(self):
        from backend.app.services.recording_name import anchored_start_utc
        self.assertEqual(anchored_start_utc("DTNTF_20261105_0700.mp4", 3600), datetime.datetime(2026, 11, 5, 0, 0))

class TestChunkedUpload(unittest.TestCase):
    """Nextcloud chunked upload v2 against a fake server: chunk sizes,
    resume, retry, and that only one chunk is ever held in memory."""
    UP = "https://diska.example/remote.php/dav/uploads/adi"

    def _file(self, size):
        import tempfile
        d = tempfile.mkdtemp()
        p = f"{d}/big video.mp4"
        with open(p, "wb") as f:
            f.write(bytes(range(256)) * (size // 256) + bytes(size % 256))
        return p

    def _routes(self, opener, have=()):
        """Wire PROPFINDs: the destination folder is empty, the upload
        folder already holds `have` (name, size)."""
        def route(req, timeout=None):
            m, url = req.get_method(), req.full_url
            opener.calls.append((m, url))
            opener.bodies.append(len(req.data) if isinstance(req.data, (bytes, bytearray)) else 0)
            if m == "PROPFIND" and url.startswith(self.UP):
                return _Resp(_propfind([(f"/remote.php/dav/uploads/adi/x/{n}", False, "e", s, "Thu, 05 Nov 2026 01:00:00 GMT") for n, s in have]))
            if m == "PROPFIND":
                return _Resp(_propfind([]))
            r = opener.fail.pop(0) if opener.fail and m == "PUT" else None
            if r:
                raise r
            return _Resp(b"")
        return route

    def _client(self, have=(), fail=()):
        class O: pass
        o = O(); o.calls, o.bodies, o.fail = [], [], list(fail)
        return DiskaClient(CONFIG, opener=self._routes(o, have)), o

    def test_chunks_then_move(self):
        p = self._file(12 * 1024 + 5)
        client, o = self._client()
        self.assertTrue(client.upload_file(p, "Folder A/Video CCTV", chunk_bytes=4096, sleep=lambda s: None))
        methods = [m for m, _ in o.calls]
        # PROPFIND dest folder, PROPFIND its free space (fake: unknown), MKCOL, PROPFIND chunks
        self.assertEqual(methods, ["PROPFIND", "PROPFIND", "MKCOL", "PROPFIND", "PUT", "PUT", "PUT", "PUT", "MOVE"])
        puts = [(u.rsplit("/", 1)[-1], n) for (m, u), n in zip(o.calls, o.bodies) if m == "PUT"]
        self.assertEqual(puts, [("00001", 4096), ("00002", 4096), ("00003", 4096), ("00004", 5)])
        self.assertTrue(o.calls[-1][1].endswith("/.file"))
        self.assertTrue(all(u.startswith(self.UP) for m, u in o.calls if m in ("MKCOL", "PUT", "MOVE")))

    def test_resume_skips_chunks_already_on_diska(self):
        p = self._file(3 * 4096)
        client, o = self._client(have=[("00001", 4096), ("00002", 100)])  # 2 is partial
        client.upload_file(p, "Folder A/Video CCTV", chunk_bytes=4096, sleep=lambda s: None)
        self.assertEqual([u.rsplit("/", 1)[-1] for m, u in o.calls if m == "PUT"], ["00002", "00003"])

    def test_dropped_connection_is_retried_but_auth_error_is_not(self):
        p = self._file(4096)
        client, o = self._client(fail=[urllib.error.URLError("timed out")])
        client.upload_file(p, "Folder A/Video CCTV", chunk_bytes=4096, sleep=lambda s: None)
        self.assertEqual([m for m, _ in o.calls].count("PUT"), 2)
        client, o = self._client(fail=[urllib.error.HTTPError("u", 401, "x", {}, None)])
        with self.assertRaises(DiskaError) as e:
            client.upload_file(p, "Folder A/Video CCTV", chunk_bytes=4096, sleep=lambda s: None)
        self.assertNotIn("s3cret", str(e.exception))
        self.assertEqual([m for m, _ in o.calls].count("PUT"), 1)

    def test_full_destination_fails_before_sending(self):
        p = self._file(3 * 4096)
        quota = (b'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:"><d:response><d:propstat><d:prop>'
                 b"<d:quota-available-bytes>5000</d:quota-available-bytes></d:prop></d:propstat></d:response></d:multistatus>")
        calls = []
        def opener(req, timeout=None):
            calls.append(req.get_method())
            if req.get_method() == "PROPFIND" and req.headers.get("Depth") == "0":
                return _Resp(quota)
            return _Resp(_propfind([]))
        with self.assertRaises(DiskaError) as e:
            DiskaClient(CONFIG, opener=opener).upload_file(p, "Folder A/Video CCTV", chunk_bytes=4096)
        self.assertEqual(e.exception.status, 507)
        self.assertNotIn("PUT", calls)
        self.assertNotIn("MKCOL", calls)

class TestUploadTarget(unittest.TestCase):
    """The browser picks the file name and folder: neither may climb out of
    the DISKA account root."""

    def test_rejects_traversal_and_keeps_normal_paths(self):
        from fastapi import HTTPException
        from backend.app.api.diska_upload import UploadTarget, _target
        client = DiskaClient(CONFIG)
        dest, key = _target(client, UploadTarget(name="a b.mp4", size=10, last_modified=1))
        self.assertEqual(dest, "Folder A/Video CCTV/a b.mp4")
        self.assertEqual(len(key), 32)
        for name, folder in [("../x.mp4", None), ("a\\b.mp4", None), ("..", None),
                             ("x.mp4", "a/../../b"), ("x.mp4", "a//b"), ("x.mp4", "./a")]:
            with self.assertRaises(HTTPException, msg=(name, folder)):
                _target(client, UploadTarget(name=name, size=10, last_modified=1, folder=folder))

class TestResultBackup(unittest.TestCase):
    """A failed result upload keeps a local copy and is retried from it next
    run, without processing the video again."""

    def test_failed_upload_is_backed_up_then_reuploaded(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from backend.app.services import diska_batch
        runner = diska_batch.DiskaBatchRunner(worker_manager=None)
        tmp = Path(tempfile.mkdtemp())
        saved = {}
        def fake_save(client, camera_id, session_id, name, start):
            d = tmp / "2026-11-24"; d.mkdir(exist_ok=True)
            (d / "v_pelanggar.xlsx").write_bytes(b"xlsx")
            return 3, "Out/2026-11-24", d
        runner._save_results = fake_save
        runner._set_file = lambda file_id, **f: saved.update(f)
        start = datetime.datetime(2026, 11, 24, 1, 0)

        timeouts = FakeOpener({("MKCOL", f"{BASE}/Out/2026-11-24/"): 504})
        with mock.patch("time.sleep"):
            runner._finish(DiskaClient(CONFIG, opener=timeouts), 1, 7, 114, "v.mp4", start)
        self.assertEqual(saved["status"], "upload_error")
        self.assertIn("backed up", saved["error_message"])
        self.assertTrue((tmp / "2026-11-24" / "v_pelanggar.xlsx").exists())
        self.assertEqual([m for m, _ in timeouts.calls].count("MKCOL"), 4)  # retried

        ok = FakeOpener({})
        runner._finish(DiskaClient(CONFIG, opener=ok), 1, 7, 114, "v.mp4", start)
        self.assertEqual(saved["status"], "done")
        self.assertIn(("PUT", f"{BASE}/Out/2026-11-24/v_pelanggar.xlsx"), ok.calls)

class TestRemoteResume(unittest.TestCase):
    """A DISKA read that drops mid-video resumes at the next frame instead
    of failing the whole hour."""

    def test_drop_mid_video_reopens_and_seeks(self):
        from unittest import mock
        from backend.app.services import worker as w
        cw = CVWorker.__new__(CVWorker)
        cw._stop_event = __import__("threading").Event()
        cw._lock = __import__("threading").Lock()
        cw.camera_config = {"video_url": "https://diska.example/v.mp4"}
        old = mock.Mock(is_url=True, frame_count=86413)
        cw._capture = old
        fresh = mock.Mock()
        with mock.patch.object(w, "VideoFileCapture", return_value=fresh), \
             mock.patch.object(cw._stop_event, "wait", return_value=False):
            self.assertTrue(cw._resume_remote(405, 0))
        fresh.seek.assert_called_once_with(405)
        old.release.assert_called_once()
        self.assertIs(cw._capture, fresh)

    def test_real_end_or_spent_budget_does_not_resume(self):
        from unittest import mock
        cw = CVWorker.__new__(CVWorker)
        cw._stop_event = __import__("threading").Event()
        cw._capture = mock.Mock(is_url=True, frame_count=86413)
        self.assertFalse(cw._resume_remote(86412, 0))                     # finished
        self.assertFalse(cw._resume_remote(405, 5))                       # attempts spent
        cw._capture = mock.Mock(is_url=False, frame_count=86413)
        self.assertFalse(cw._resume_remote(405, 0))                       # local file


class TestBatchVideoRetry(unittest.TestCase):
    def test_failed_video_is_rerun_before_marked_error(self):
        from unittest import mock
        from backend.app.services import diska_batch
        manager = mock.Mock()
        manager.get_status.side_effect = [
            {"status": "error", "error_message": "remote video ended early: 405 of 86413 frames read"},
            {"status": "stopped", "completed": True},
        ]
        manager.current_session_id.return_value = 9
        manager.get_recording_start.return_value = None
        runner = diska_batch.DiskaBatchRunner(manager)
        runner._stop.wait = lambda s: False
        updates = []
        runner._set_file = lambda file_id, **f: updates.append(f)
        runner._finish = mock.Mock()
        row = mock.Mock(path="F/Jl. Lingkar Selatan DTNTF 12-2-2026, 14.59.57 GMT+7 - 12-2-2026, 15.59.57 GMT+7.mp4",
                        status="queued", session_id=None, recording_start=None)
        db = mock.Mock(); db.query.return_value.filter.return_value.one.return_value = row
        with mock.patch.object(diska_batch, "SessionLocal", return_value=db):
            runner._process_one(DiskaClient(CONFIG, opener=FakeOpener({})), 1, 2)
        self.assertEqual(manager.start_recorded.call_count, 2)
        self.assertTrue(any("retrying (2/3)" in (u.get("error_message") or "") for u in updates))
        runner._finish.assert_called_once()
        self.assertFalse(any(u.get("status") == "error" for u in updates))
