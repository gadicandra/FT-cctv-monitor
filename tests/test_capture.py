# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for vision.video.capture module."""
import unittest
from pathlib import Path

from vision.video.capture import VideoFileCapture, VideoOpenError


class TestVideoCapture(unittest.TestCase):
    def test_non_existent_file_raises_file_not_found(self) -> None:
        """Verify FileNotFoundError is raised when file does not exist."""
        non_existent = Path("non_existent_video_file.mp4")
        with self.assertRaises(FileNotFoundError):
            VideoFileCapture(non_existent)

    def test_directory_path_raises_file_not_found(self) -> None:
        """Verify FileNotFoundError is raised when path is a directory."""
        dir_path = Path(__file__).parent
        with self.assertRaises(FileNotFoundError):
            VideoFileCapture(dir_path)

    def test_invalid_codec_file_raises_video_open_error(self) -> None:
        """Verify VideoOpenError is raised when OpenCV cannot decode a dummy text file."""
        dummy_file = Path(__file__).parent / "dummy_corrupt.mp4"
        dummy_file.write_text("not a video file")
        try:
            with self.assertRaises(VideoOpenError):
                VideoFileCapture(dummy_file)
        finally:
            if dummy_file.exists():
                dummy_file.unlink()


if __name__ == "__main__":
    unittest.main()
