# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for RTSP credential resolution (FR-24, PRD Section 15.1)."""
import os
import unittest
from unittest import mock

from backend.app.services.rtsp_credential_service import CredentialResolutionError, resolve_rtsp_url


class TestResolveRtspUrl(unittest.TestCase):
    def test_no_credential_ref_returns_the_url_unchanged(self):
        self.assertEqual(
            resolve_rtsp_url("rtsps://10.2.10.70:7441/path", None),
            "rtsps://10.2.10.70:7441/path",
        )

    def test_substitutes_the_placeholder_with_the_env_var_value(self):
        with mock.patch.dict(os.environ, {"TEST_RTSP_TOKEN": "abc123"}):
            result = resolve_rtsp_url("rtsps://10.2.10.70:7441/{credential}?enableSrtp", "TEST_RTSP_TOKEN")
        self.assertEqual(result, "rtsps://10.2.10.70:7441/abc123?enableSrtp")

    def test_raises_if_the_env_var_is_not_set(self):
        os.environ.pop("DEFINITELY_NOT_SET_XYZ", None)
        with self.assertRaises(CredentialResolutionError):
            resolve_rtsp_url("rtsps://10.2.10.70:7441/{credential}", "DEFINITELY_NOT_SET_XYZ")

    def test_raises_if_the_env_var_is_set_but_empty(self):
        with mock.patch.dict(os.environ, {"TEST_EMPTY_TOKEN": ""}):
            with self.assertRaises(CredentialResolutionError):
                resolve_rtsp_url("rtsps://10.2.10.70:7441/{credential}", "TEST_EMPTY_TOKEN")


if __name__ == "__main__":
    unittest.main()
