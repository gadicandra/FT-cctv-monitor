# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for the RTSP branch of capture_reference_frame (FR-05 + FR-24).

Uses a fake RTSPCapture -- no real network/camera involved. The live
camera itself is exercised manually, not in the automated suite (see
docs/progress.md's M1.6 section).
"""
import os
import unittest
from unittest import mock

from backend.app.services import frame_capture_service
from vision.video.capture import RTSPConnectionError

TEMPLATE_URL = "rtsps://10.2.10.70:7441/{credential}?enableSrtp"


class _FakeRTSPCapture:
    def __init__(self, url: str):
        self.url = url
        self.released = False

    @property
    def resolution(self):
        return (1280, 720)

    def read(self):
        return "a-fake-frame"

    def release(self):
        self.released = True


class _FakeRTSPCaptureThatNeverOpens:
    def __init__(self, url: str):
        raise RTSPConnectionError("Could not open RTSP stream at 10.2.10.70:7441")


class TestCaptureReferenceFrameRTSP(unittest.TestCase):
    def setUp(self):
        os.environ["TEST_RTSP_TOKEN"] = "abc123"

    def tearDown(self):
        os.environ.pop("TEST_RTSP_TOKEN", None)

    def test_captures_a_frame_using_the_resolved_credential(self):
        with mock.patch.object(frame_capture_service, "RTSPCapture", _FakeRTSPCapture), \
             mock.patch.object(frame_capture_service.cv2, "imwrite") as mock_imwrite:
            path, width, height = frame_capture_service.capture_reference_frame(
                camera_id=999999,
                source_type="rtsp",
                source_url=TEMPLATE_URL,
                credential_ref="TEST_RTSP_TOKEN",
            )

        self.assertEqual((width, height), (1280, 720))
        mock_imwrite.assert_called_once()
        # The frame written to disk is the fake frame, not a real JPEG --
        # what matters here is that imwrite got the resolved-URL capture's
        # frame, not that the JPEG bytes are real.
        self.assertEqual(mock_imwrite.call_args[0][1], "a-fake-frame")

    def test_missing_credential_env_var_raises_frame_capture_error(self):
        with mock.patch.object(frame_capture_service, "RTSPCapture", _FakeRTSPCapture):
            with self.assertRaises(frame_capture_service.FrameCaptureError):
                frame_capture_service.capture_reference_frame(
                    camera_id=999999,
                    source_type="rtsp",
                    source_url=TEMPLATE_URL,
                    credential_ref="DEFINITELY_NOT_SET_XYZ",
                )

    def test_connection_failure_becomes_a_frame_capture_error(self):
        with mock.patch.object(frame_capture_service, "RTSPCapture", _FakeRTSPCaptureThatNeverOpens):
            with self.assertRaises(frame_capture_service.FrameCaptureError):
                frame_capture_service.capture_reference_frame(
                    camera_id=999999,
                    source_type="rtsp",
                    source_url=TEMPLATE_URL,
                    credential_ref="TEST_RTSP_TOKEN",
                )

    def test_unknown_source_type_raises_frame_capture_error(self):
        with self.assertRaises(frame_capture_service.FrameCaptureError):
            frame_capture_service.capture_reference_frame(
                camera_id=999999,
                source_type="webcam",
                source_url="whatever",
            )


if __name__ == "__main__":
    unittest.main()
