"""
Unit tests for TikTok Downloader, live config, and bug reporting modules.
"""

import os
import unittest

from app.bug_reporter import build_mailto_url, collect_diagnostics
from app.downloader import (
    TikTokDownloader,
    get_default_download_dir,
    get_ffmpeg_executable,
    is_account_url_or_handle,
    is_video_url,
    normalize_account_input,
)
from app.live_service import is_newer_version, parse_version


class TestTikTokDownloader(unittest.TestCase):

    def test_normalize_account_input(self):
        self.assertEqual(normalize_account_input("@tiktokuser"), "https://www.tiktok.com/@tiktokuser")
        self.assertEqual(normalize_account_input("tiktokuser"), "https://www.tiktok.com/@tiktokuser")
        self.assertEqual(
            normalize_account_input("https://www.tiktok.com/@tiktokuser"),
            "https://www.tiktok.com/@tiktokuser",
        )
        self.assertEqual(
            normalize_account_input("https://www.tiktok.com/@tiktokuser?lang=en&is_copy_url=1"),
            "https://www.tiktok.com/@tiktokuser",
        )
        with self.assertRaises(ValueError):
            normalize_account_input("   ")

    def test_is_video_url(self):
        self.assertTrue(is_video_url("https://www.tiktok.com/@username/video/7123456789012345678"))
        self.assertTrue(is_video_url("https://www.tiktok.com/@username/photo/7123456789012345678"))
        self.assertTrue(is_video_url("https://vm.tiktok.com/ZM8abc123/"))
        self.assertTrue(is_video_url("https://vt.tiktok.com/ZS8abc123/"))
        self.assertFalse(is_video_url("https://www.tiktok.com/@username"))
        self.assertFalse(is_video_url("@username"))

    def test_is_account_url_or_handle(self):
        self.assertTrue(is_account_url_or_handle("@username"))
        self.assertTrue(is_account_url_or_handle("https://www.tiktok.com/@username"))
        self.assertTrue(is_account_url_or_handle("someuser"))
        self.assertTrue(is_account_url_or_handle("@crimelittle.news"))

    def test_ffmpeg_and_default_dir(self):
        ffmpeg_path = get_ffmpeg_executable()
        self.assertIsNotNone(ffmpeg_path, "FFmpeg executable must be located")
        self.assertTrue(os.path.exists(ffmpeg_path), f"FFmpeg path must exist on disk: {ffmpeg_path}")

        default_dir = get_default_download_dir()
        self.assertTrue(os.path.isdir(default_dir))

    def test_downloader_options_and_cancel(self):
        downloader = TikTokDownloader(base_output_dir="./test_downloads")

        self.assertFalse(downloader.is_cancelled())
        downloader.cancel()
        self.assertTrue(downloader.is_cancelled())
        downloader.reset_cancel()
        self.assertFalse(downloader.is_cancelled())

        downloader.apply_live_config({
            "impersonate_profiles": ["chrome131", "chrome124"],
            "video_format": "best[acodec!=none]/best",
        })
        self.assertEqual(downloader.impersonate_profiles, ["chrome131", "chrome124"])
        self.assertEqual(downloader.video_format, "best[acodec!=none]/best")

        opts = downloader._get_base_ydl_opts(
            output_template="test_tmpl",
            audio_only=False,
            save_metadata=True,
            archive_file="test_archive.txt",
            max_videos=10,
        )
        self.assertEqual(opts["outtmpl"], "test_tmpl")
        self.assertIn("acodec!=none", opts["format"])
        self.assertTrue(opts.get("writeinfojson"))
        self.assertEqual(opts.get("download_archive"), "test_archive.txt")
        self.assertEqual(opts.get("playlistend"), 10)
        self.assertIn("ffmpeg_location", opts)

        audio_opts = downloader._get_base_ydl_opts(output_template="test_tmpl", audio_only=True)
        self.assertEqual(audio_opts["format"], "bestaudio/best")
        self.assertTrue(any(p.get("key") == "FFmpegExtractAudio" for p in audio_opts.get("postprocessors", [])))

    def test_version_and_bug_reporter(self):
        self.assertEqual(parse_version("v2.1.0"), (2, 1, 0))
        self.assertTrue(is_newer_version("2.1.0", "2.0.0"))
        self.assertFalse(is_newer_version("2.0.0", "2.0.0"))

        diag = collect_diagnostics("Timeout error", ["[INFO] Started", "[ERROR] Timeout"])
        self.assertIn("Timeout error", diag)
        self.assertIn("[ERROR] Timeout", diag)

        mailto = build_mailto_url("test@example.com", "Subject", "Body text")
        self.assertTrue(mailto.startswith("mailto:test@example.com?"))

    def test_live_launcher_atomic_extract(self):
        import io
        import tempfile
        import zipfile
        from main_launcher import _extract_zip_atomic

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("app/__init__.py", "# live test\n")

        with tempfile.TemporaryDirectory() as td:
            dest = os.path.join(td, "app_pkg")
            _extract_zip_atomic(buf.getvalue(), dest)
            self.assertTrue(os.path.exists(os.path.join(dest, "app", "__init__.py")))


if __name__ == "__main__":
    unittest.main()
