"""
Core TikTok Downloader module leveraging yt-dlp, curl-cffi, and imageio-ffmpeg.
"""

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import yt_dlp

from app.config import DEFAULT_IMPERSONATE_PROFILES, DEFAULT_VIDEO_FORMAT

try:
    import imageio_ffmpeg
    DEFAULT_FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    DEFAULT_FFMPEG_PATH = None

logger = logging.getLogger("TikTokDownloader")


class DownloadCancelledError(Exception):
    """Raised cleanly when the user clicks Stop Download."""


def get_default_download_dir() -> str:
    """
    Returns a guaranteed user-writable default downloads directory.
    When frozen as a standalone EXE, uses ~/Downloads/TikTokDownloader so team PCs
    never fail due to read-only folders or shortcut working directories.
    """
    if getattr(sys, "frozen", False):
        candidate = os.path.join(os.path.expanduser("~"), "Downloads", "TikTokDownloader")
    else:
        cwd = os.getcwd()
        if "system32" in cwd.lower():
            candidate = os.path.join(os.path.expanduser("~"), "Downloads", "TikTokDownloader")
        else:
            candidate = os.path.abspath(os.path.join(cwd, "downloads"))
    try:
        os.makedirs(candidate, exist_ok=True)
        return os.path.abspath(candidate)
    except Exception:
        fallback = os.path.join(os.path.expanduser("~"), "TikTokDownloader_Downloads")
        os.makedirs(fallback, exist_ok=True)
        return os.path.abspath(fallback)


def get_ffmpeg_executable() -> Optional[str]:
    """Find a working ffmpeg executable path (supports standard Python and frozen PyInstaller)."""
    if getattr(sys, "frozen", False):
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        for root, _, files in os.walk(base_dir):
            for f in files:
                if f.lower().startswith("ffmpeg") and f.lower().endswith(".exe"):
                    return os.path.join(root, f)

    if DEFAULT_FFMPEG_PATH and os.path.exists(DEFAULT_FFMPEG_PATH):
        return DEFAULT_FFMPEG_PATH

    return shutil.which("ffmpeg")


def detect_target_type(raw_input: str) -> str:
    """
    Auto-detects whether the user provided a single video URL or an account handle/URL.
    Returns: 'video', 'account', or 'unknown'
    """
    cleaned = raw_input.strip()
    if not cleaned:
        return "unknown"
    if is_video_url(cleaned):
        return "video"
    if is_account_url_or_handle(cleaned):
        return "account"
    return "unknown"


def normalize_account_input(user_input: str) -> str:
    """
    Normalizes a TikTok username or URL into a standard TikTok profile URL.
    """
    cleaned = user_input.strip()
    if not cleaned:
        raise ValueError("Account input cannot be empty.")

    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        match = re.search(r"tiktok\.com/@([\w\.-]+)", cleaned)
        if match:
            return f"https://www.tiktok.com/@{match.group(1)}"
        return cleaned

    if cleaned.startswith("tiktok.com") or cleaned.startswith("www.tiktok.com"):
        return f"https://{cleaned}"

    if cleaned.startswith("@"):
        username = cleaned.lstrip("@").strip()
        if not username:
            raise ValueError("Invalid username format.")
        return f"https://www.tiktok.com/@{username}"

    return f"https://www.tiktok.com/@{cleaned}"


def is_video_url(url: str) -> bool:
    """Check if the provided string looks like a single TikTok video URL."""
    url = url.strip()
    patterns = [
        r"tiktok\.com/@[\w\.-]+/video/\d+",
        r"tiktok\.com/@[\w\.-]+/photo/\d+",
        r"tiktok\.com/v/\d+",
        r"vm\.tiktok\.com/[\w\.-]+",
        r"vt\.tiktok\.com/[\w\.-]+",
        r"tiktok\.com/t/[\w\.-]+",
    ]
    return any(re.search(p, url) for p in patterns)


def is_account_url_or_handle(target: str) -> bool:
    """Check if target represents a user profile/account."""
    target = target.strip()
    if target.startswith("@"):
        return True
    if re.search(r"tiktok\.com/@[\w\.-]+/?(?:$|[?#])", target):
        return True
    if "/" not in target and " " not in target and re.match(r"^[\w\.-]+$", target) and "." not in target:
        return True
    if "/" not in target and " " not in target and target.isalnum():
        return True
    return False


class NormalizeAudioPostProcessor(yt_dlp.postprocessor.PostProcessor):
    """
    Ensures downloaded videos have standard AAC (LC) stereo audio tracks
    so Windows Media Player, Movies & TV, Premiere, and all devices play sound reliably.
    Runs silently without flashing console windows on Windows.
    """

    def __init__(self, ffmpeg_path: Optional[str] = None):
        super().__init__()
        self.ffmpeg_path = ffmpeg_path or get_ffmpeg_executable()

    def run(self, info):
        filepath = info.get("filepath")
        if not filepath or not os.path.exists(filepath):
            return [], info

        ext = os.path.splitext(filepath)[1].lower()
        if ext not in (".mp4", ".mkv", ".mov"):
            return [], info

        if not self.ffmpeg_path or not os.path.exists(self.ffmpeg_path):
            return [], info

        tmp_file = filepath + ".norm.mp4"
        cmd = [
            self.ffmpeg_path, "-y", "-i", filepath,
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            tmp_file,
        ]
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
        try:
            res = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
                timeout=120,
            )
            if res.returncode == 0 and os.path.exists(tmp_file) and os.path.getsize(tmp_file) > 0:
                os.replace(tmp_file, filepath)
            elif os.path.exists(tmp_file):
                os.remove(tmp_file)
        except Exception:
            if os.path.exists(tmp_file):
                try:
                    os.remove(tmp_file)
                except Exception:
                    pass
        return [], info


class DownloaderLogger:
    """Redirects yt-dlp internal messages to an optional custom callback."""

    def __init__(self, callback: Optional[Callable[[str, str], None]] = None):
        self.callback = callback

    def debug(self, msg: str):
        if msg.startswith("[debug] "):
            return
        if self.callback:
            self.callback(msg, "debug")

    def info(self, msg: str):
        if self.callback:
            self.callback(msg, "info")

    def warning(self, msg: str):
        if self.callback:
            self.callback(msg, "warning")

    def error(self, msg: str):
        if self.callback:
            self.callback(msg, "error")


class TikTokDownloader:
    """
    TikTok Downloader for individual videos, complete accounts, and bulk batches.
    Supports immediate cancellation, retries, live config updates, and proxy routing.
    """

    def __init__(
        self,
        base_output_dir: Optional[str] = None,
        ffmpeg_path: Optional[str] = None,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        log_callback: Optional[Callable[[str, str], None]] = None,
        proxy: Optional[str] = None,
    ):
        self.base_output_dir = os.path.abspath(base_output_dir) if base_output_dir else get_default_download_dir()
        os.makedirs(self.base_output_dir, exist_ok=True)
        self.ffmpeg_path = ffmpeg_path or get_ffmpeg_executable()
        self.progress_callback = progress_callback
        self.log_callback = log_callback
        self.proxy = proxy or os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or os.environ.get("ALL_PROXY")
        self.impersonate_profiles: List[str] = list(DEFAULT_IMPERSONATE_PROFILES)
        self.video_format: str = DEFAULT_VIDEO_FORMAT
        self._cancel_event = threading.Event()
        self.last_run_summary: Dict[str, Any] = {}

    def apply_live_config(self, live_cfg: Dict[str, Any]) -> None:
        """Applies live settings fetched from GitHub manifest."""
        if not isinstance(live_cfg, dict):
            return
        profiles = live_cfg.get("impersonate_profiles")
        if isinstance(profiles, list) and profiles:
            self.impersonate_profiles = [str(p) for p in profiles if p]
        fmt = live_cfg.get("video_format")
        if isinstance(fmt, str) and fmt.strip():
            self.video_format = fmt.strip()

    def cancel(self) -> None:
        """Requests immediate cancellation of any active download."""
        self._cancel_event.set()
        if self.log_callback:
            self.log_callback("Stop requested — halting downloads...", "warning")

    def reset_cancel(self) -> None:
        """Resets cancellation state before starting a new download."""
        self._cancel_event.clear()

    def is_cancelled(self) -> bool:
        """Returns True if cancellation was requested."""
        return self._cancel_event.is_set()

    def _emit_log(self, msg: str, level: str = "info") -> None:
        if self.log_callback:
            self.log_callback(msg, level)

    def test_connection(self) -> Dict[str, Any]:
        """Tests whether TikTok is reachable from the current network or proxy."""
        try:
            from curl_cffi import requests

            proxies = {"http": self.proxy, "https": self.proxy} if self.proxy else None
            sess = requests.Session(impersonate=self.impersonate_profiles[0], proxies=proxies)
            r = sess.get("https://www.tiktok.com", timeout=8)
            return {"success": True, "status": r.status_code, "message": "Connection to TikTok successful!"}
        except Exception as e:
            err = str(e)
            if "timed out" in err.lower() or "curl: (28)" in err:
                return {
                    "success": False,
                    "status": 0,
                    "message": "Connection timed out. TikTok may be blocked on your network/ISP. Enable a VPN (e.g. Cloudflare WARP 1.1.1.1) or set a Proxy.",
                }
            return {"success": False, "status": 0, "message": f"Connection failed: {err}"}

    def _get_base_ydl_opts(
        self,
        output_template: str,
        audio_only: bool = False,
        save_metadata: bool = False,
        save_thumbnail: bool = False,
        archive_file: Optional[str] = None,
        max_videos: Optional[int] = None,
        ignore_errors: bool = True,
    ) -> Dict[str, Any]:
        """Builds standard yt-dlp configuration dictionary."""
        opts: Dict[str, Any] = {
            "outtmpl": output_template,
            "quiet": True,
            "no_warnings": False,
            "ignoreerrors": ignore_errors,
            "retries": 3,
            "fragment_retries": 3,
            "socket_timeout": 20,
            "windowsfilenames": True,
            "logger": DownloaderLogger(self.log_callback),
            "progress_hooks": [self._handle_progress_hook],
        }

        if self.proxy:
            opts["proxy"] = self.proxy

        if self.ffmpeg_path:
            opts["ffmpeg_location"] = self.ffmpeg_path

        if archive_file:
            opts["download_archive"] = archive_file

        if max_videos and max_videos > 0:
            opts["playlistend"] = max_videos

        if audio_only:
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ]
        else:
            opts["format"] = self.video_format

        if save_metadata:
            opts["writeinfojson"] = True

        if save_thumbnail:
            opts["writethumbnail"] = True

        return opts

    def _handle_progress_hook(self, d: Dict[str, Any]):
        """Internal hook to check cancellation and forward yt-dlp progress."""
        if self.is_cancelled():
            raise DownloadCancelledError("Download cancelled by user.")

        if not self.progress_callback:
            return

        status = d.get("status")
        payload = {
            "status": status,
            "filename": d.get("filename", ""),
            "downloaded_bytes": d.get("downloaded_bytes", 0),
            "total_bytes": d.get("total_bytes") or d.get("total_bytes_estimate", 0),
            "speed": d.get("speed", 0),
            "eta": d.get("eta", 0),
            "info_dict": d.get("info_dict", {}),
        }

        if payload["total_bytes"] and payload["total_bytes"] > 0:
            payload["percentage"] = (payload["downloaded_bytes"] / payload["total_bytes"]) * 100
        else:
            payload["percentage"] = 0.0

        self.progress_callback(payload)

    def extract_info(self, url: str) -> Optional[Dict[str, Any]]:
        """Extracts metadata for a URL without downloading it."""
        opts = {
            "quiet": True,
            "extract_flat": True,
            "logger": DownloaderLogger(self.log_callback),
        }
        if self.proxy:
            opts["proxy"] = self.proxy
        if self.ffmpeg_path:
            opts["ffmpeg_location"] = self.ffmpeg_path

        with yt_dlp.YoutubeDL(opts) as ydl:
            try:
                return ydl.extract_info(url, download=False)
            except Exception as e:
                self._emit_log(f"Failed to fetch metadata: {e}", "error")
                return None

    def _download_with_retry(
        self,
        url: str,
        opts: Dict[str, Any],
        audio_only: bool = False,
        attempts: int = 2,
    ) -> bool:
        """Downloads a URL with retry logic and immediate stop responsiveness."""
        strict_opts = dict(opts)
        strict_opts["ignoreerrors"] = False

        for attempt in range(1, attempts + 1):
            if self.is_cancelled():
                raise DownloadCancelledError("Download cancelled by user.")
            try:
                with yt_dlp.YoutubeDL(strict_opts) as ydl:
                    if not audio_only:
                        ydl.add_post_processor(NormalizeAudioPostProcessor(self.ffmpeg_path))
                    ret_code = ydl.download([url])
                    if ret_code == 0:
                        return True
            except DownloadCancelledError:
                raise
            except Exception as e:
                if self.is_cancelled():
                    raise DownloadCancelledError("Download cancelled by user.") from e
                if attempt < attempts:
                    self._emit_log(f"Retry {attempt}/{attempts - 1} for {url} ({e})", "warning")
                    time.sleep(1.5)
                else:
                    self._emit_log(f"Failed to download {url}: {e}", "error")
        return False

    def download_single(
        self,
        url: str,
        output_dir: Optional[str] = None,
        audio_only: bool = False,
        save_metadata: bool = False,
        save_thumbnail: bool = False,
        reset_stop: bool = True,
    ) -> bool:
        """Downloads a single TikTok video or audio."""
        if reset_stop:
            self.reset_cancel()

        dest_dir = os.path.abspath(output_dir or os.path.join(self.base_output_dir, "singles"))
        os.makedirs(dest_dir, exist_ok=True)

        out_template = os.path.join(dest_dir, "%(upload_date>%Y-%m-%d)s_%(id)s_%(title).50s.%(ext)s")
        opts = self._get_base_ydl_opts(
            output_template=out_template,
            audio_only=audio_only,
            save_metadata=save_metadata,
            save_thumbnail=save_thumbnail,
        )

        self._emit_log(f"Starting single download for: {url}", "info")
        try:
            ok = self._download_with_retry(url, opts, audio_only=audio_only, attempts=2)
            self.last_run_summary = {"downloaded": 1 if ok else 0, "skipped": 0, "failed": 0 if ok else 1, "cancelled": False}
            return ok
        except DownloadCancelledError:
            self.last_run_summary = {"downloaded": 0, "skipped": 0, "failed": 0, "cancelled": True}
            self._emit_log("Download stopped by user.", "warning")
            return False

    def _is_waf_challenge(self, html: str) -> bool:
        """Accurately checks whether TikTok served a Slardar WAF challenge page."""
        if not html:
            return True
        if "__UNIVERSAL_DATA_FOR_REHYDRATION__" in html and '"secUid"' in html:
            return False
        return (
            "Please wait..." in html
            or "_wafchallengeid" in html
            or 'id="cs"' in html
            or ("slardarwaf" in html.lower() and "__UNIVERSAL_DATA_FOR_REHYDRATION__" not in html)
        )

    def fetch_account_video_urls(self, username: str, max_videos: Optional[int] = None) -> List[str]:
        """
        Extracts video URLs for a TikTok user using curl_cffi with browser impersonation
        and Slardar WAF bypass, avoiding yt-dlp's 'Unable to extract secondary user ID' error.
        """
        clean_username = username.lstrip("@").strip()
        profile_url = f"https://www.tiktok.com/@{clean_username}"

        try:
            from curl_cffi import requests
        except ImportError:
            return []

        proxies = {"http": self.proxy, "https": self.proxy} if self.proxy else None

        sess = None
        sec_uid = ""
        last_error = ""

        for profile in self.impersonate_profiles:
            if self.is_cancelled():
                raise DownloadCancelledError("Download cancelled by user.")

            try:
                sess = requests.Session(impersonate=profile, proxies=proxies)
                r = sess.get(profile_url, timeout=15)
            except Exception as e:
                last_error = str(e)
                if "timed out" in last_error.lower() or "curl: (28)" in last_error:
                    self._emit_log(
                        f"Connection timed out reaching TikTok for @{clean_username}. "
                        "TikTok may be blocked on your network/ISP. Enable a VPN (e.g. Cloudflare WARP 1.1.1.1) or set a Proxy in Settings.",
                        "error",
                    )
                    return []
                continue

            if self._is_waf_challenge(r.text):
                self._emit_log(f"Bypassing security challenge for @{clean_username}...", "info")
                try:
                    ydl = yt_dlp.YoutubeDL({"quiet": True, **({"proxy": self.proxy} if self.proxy else {})})
                    ie = yt_dlp.extractor.tiktok.TikTokUserIE(ydl)
                    ie._solve_challenge_and_set_cookies(r.text)
                    for c in ydl.cookiejar:
                        sess.cookies.set(c.name, c.value, domain=".tiktok.com")
                    r = sess.get(profile_url, timeout=15)
                except Exception as e:
                    self._emit_log(f"Challenge solving warning ({profile}): {e}", "warning")

            m = re.findall(r'"secUid":"([^"]+)"', r.text)
            if m:
                sec_uid = m[0]
                break

            match = re.search(r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', r.text)
            if match:
                try:
                    u_data = json.loads(match.group(1))
                    user_info = u_data.get("__DEFAULT_SCOPE__", {}).get("webapp.user-detail", {}).get("userInfo", {})
                    sec_uid = user_info.get("user", {}).get("secUid", "")
                    if sec_uid:
                        break
                except Exception:
                    pass

        if not sec_uid or sess is None:
            if last_error:
                self._emit_log(f"Profile connection error: {last_error}", "warning")
            return []

        self._emit_log(f"Account verified for @{clean_username}. Discovering videos...", "info")

        video_urls: List[str] = []
        seen_urls = set()
        seen_cursors = set()
        cursor = "0"
        has_more = True
        empty_retries = 0

        while has_more:
            if self.is_cancelled():
                raise DownloadCancelledError("Download cancelled by user.")

            if cursor in seen_cursors:
                break
            seen_cursors.add(cursor)

            api_url = "https://www.tiktok.com/api/creator/item_list/"
            params = {
                "aid": "1988",
                "app_language": "en",
                "app_name": "tiktok_web",
                "browser_language": "en-US",
                "browser_name": "Mozilla",
                "browser_online": "true",
                "browser_platform": "Win32",
                "browser_version": "5.0 (Windows)",
                "channel": "tiktok_web",
                "cookie_enabled": "true",
                "count": "15",
                "cursor": cursor,
                "device_platform": "web_pc",
                "focus_state": "true",
                "from_page": "user",
                "history_len": "2",
                "is_fullscreen": "false",
                "is_page_visible": "true",
                "language": "en",
                "os": "windows",
                "priority_region": "",
                "referer": "",
                "region": "US",
                "screen_height": "1080",
                "screen_width": "1920",
                "secUid": sec_uid,
                "type": "1",
                "tz_name": "UTC",
                "verifyFp": "verify_1234567",
                "webcast_language": "en",
            }

            try:
                resp = sess.get(api_url, params=params, headers={"Referer": profile_url}, timeout=15)
                if not resp.content:
                    if empty_retries < 2:
                        empty_retries += 1
                        time.sleep(1.0)
                        seen_cursors.discard(cursor)
                        continue
                    break
                data = resp.json()
            except Exception:
                if empty_retries < 2:
                    empty_retries += 1
                    time.sleep(1.0)
                    seen_cursors.discard(cursor)
                    continue
                break

            empty_retries = 0
            items = data.get("itemList", [])
            if not items:
                break

            added_in_page = 0
            for item in items:
                vid = item.get("id")
                if vid:
                    v_url = f"https://www.tiktok.com/@{clean_username}/video/{vid}"
                    if v_url not in seen_urls:
                        seen_urls.add(v_url)
                        video_urls.append(v_url)
                        added_in_page += 1
                    if max_videos and len(video_urls) >= max_videos:
                        return video_urls

            if added_in_page == 0:
                break

            has_more = bool(data.get("hasMorePrevious", False))
            last_time = items[-1].get("createTime")
            if last_time:
                next_cursor = str(int(last_time) * 1000)
                if next_cursor == cursor:
                    next_cursor = str(int(last_time) * 1000 - 1000)
                cursor = next_cursor
            else:
                break
            time.sleep(0.35)

        return video_urls

    def download_account(
        self,
        account_input: str,
        output_dir: Optional[str] = None,
        max_videos: Optional[int] = None,
        audio_only: bool = False,
        save_metadata: bool = False,
        save_thumbnail: bool = False,
        use_archive: bool = True,
        reset_stop: bool = True,
    ) -> bool:
        """
        Downloads all or recent videos from a TikTok account profile.
        """
        if reset_stop:
            self.reset_cancel()

        profile_url = normalize_account_input(account_input)
        match = re.search(r"@([\w\.-]+)", profile_url)
        username = match.group(1) if match else "account"

        dest_dir = os.path.abspath(output_dir or os.path.join(self.base_output_dir, username))
        os.makedirs(dest_dir, exist_ok=True)

        archive_file = os.path.join(dest_dir, "archive.txt") if use_archive else None

        archived_ids = set()
        if archive_file and os.path.exists(archive_file):
            with open(archive_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    parts = line.strip().split()
                    if parts:
                        archived_ids.add(parts[-1])

        limit_str = f"{max_videos} videos" if max_videos else "all available videos"
        self._emit_log(f"Starting account download for @{username} ({limit_str})...", "info")
        self._emit_log(f"Saving to: {dest_dir}", "info")

        try:
            video_urls = self.fetch_account_video_urls(username, max_videos=max_videos)

            if video_urls:
                self._emit_log(f"Found {len(video_urls)} video(s) on @{username}. Starting downloads...", "info")
                out_template = os.path.join(dest_dir, "%(upload_date>%Y-%m-%d)s_%(id)s_%(title).50s.%(ext)s")
                opts = self._get_base_ydl_opts(
                    output_template=out_template,
                    audio_only=audio_only,
                    save_metadata=save_metadata,
                    save_thumbnail=save_thumbnail,
                )

                success_count = 0
                skipped_count = 0
                failed_count = 0

                for idx, v_url in enumerate(video_urls, 1):
                    if self.is_cancelled():
                        raise DownloadCancelledError("Download cancelled by user.")

                    v_match = re.search(r"/video/(\d+)", v_url)
                    vid = v_match.group(1) if v_match else ""
                    if vid and vid in archived_ids:
                        skipped_count += 1
                        self._emit_log(f"[{idx}/{len(video_urls)}] Skipping already downloaded: {vid}", "info")
                        continue

                    self._emit_log(f"[{idx}/{len(video_urls)}] Downloading {v_url}...", "info")
                    ok = self._download_with_retry(v_url, opts, audio_only=audio_only, attempts=2)
                    if ok:
                        success_count += 1
                        if archive_file and vid:
                            archived_ids.add(vid)
                            try:
                                with open(archive_file, "a", encoding="utf-8") as f:
                                    f.write(f"tiktok {vid}\n")
                            except Exception:
                                pass
                    else:
                        failed_count += 1

                    # Notify progress tracker of overall bulk item completion
                    if self.progress_callback:
                        self.progress_callback({
                            "status": "batch_item",
                            "current": idx,
                            "total": len(video_urls),
                            "downloaded": success_count,
                            "skipped": skipped_count,
                            "failed": failed_count,
                        })

                self.last_run_summary = {
                    "downloaded": success_count,
                    "skipped": skipped_count,
                    "failed": failed_count,
                    "total": len(video_urls),
                    "cancelled": False,
                }
                self._emit_log(
                    f"Finished @{username}: {success_count} downloaded, {skipped_count} skipped, {failed_count} failed.",
                    "info",
                )
                return success_count > 0 or skipped_count > 0

            # Fallback to standard yt-dlp extraction
            self._emit_log("Falling back to standard extractor...", "info")
            out_template = os.path.join(dest_dir, "%(upload_date>%Y-%m-%d)s_%(id)s_%(title).50s.%(ext)s")
            opts = self._get_base_ydl_opts(
                output_template=out_template,
                audio_only=audio_only,
                save_metadata=save_metadata,
                save_thumbnail=save_thumbnail,
                archive_file=archive_file,
                max_videos=max_videos,
            )

            with yt_dlp.YoutubeDL(opts) as ydl:
                if not audio_only:
                    ydl.add_post_processor(NormalizeAudioPostProcessor(self.ffmpeg_path))
                ret_code = ydl.download([profile_url])
                ok = ret_code == 0
                self.last_run_summary = {"downloaded": 1 if ok else 0, "skipped": 0, "failed": 0 if ok else 1, "cancelled": False}
                return ok

        except DownloadCancelledError:
            self.last_run_summary = {"downloaded": 0, "skipped": 0, "failed": 0, "cancelled": True}
            self._emit_log(f"Account download for @{username} stopped by user.", "warning")
            return False

    def download_batch(
        self,
        urls: List[str],
        output_dir: Optional[str] = None,
        audio_only: bool = False,
        save_metadata: bool = False,
        save_thumbnail: bool = False,
        max_per_account: Optional[int] = None,
    ) -> Dict[str, bool]:
        """
        Downloads a batch of mixed TikTok video URLs and/or @account handles.
        """
        self.reset_cancel()
        clean_items = [u.strip() for u in urls if u.strip() and not u.strip().startswith("#")]
        results: Dict[str, bool] = {}
        success_count = 0
        failed_count = 0

        batch_dir = os.path.abspath(output_dir or os.path.join(self.base_output_dir, "batch"))
        os.makedirs(batch_dir, exist_ok=True)

        try:
            for idx, clean_url in enumerate(clean_items, 1):
                if self.is_cancelled():
                    raise DownloadCancelledError("Download cancelled by user.")

                self._emit_log(f"[Batch {idx}/{len(clean_items)}] Processing: {clean_url}", "info")
                target_type = detect_target_type(clean_url)

                try:
                    if target_type == "account":
                        ok = self.download_account(
                            account_input=clean_url,
                            output_dir=output_dir,
                            max_videos=max_per_account,
                            audio_only=audio_only,
                            save_metadata=save_metadata,
                            save_thumbnail=save_thumbnail,
                            reset_stop=False,
                        )
                    else:
                        ok = self.download_single(
                            clean_url,
                            output_dir=batch_dir,
                            audio_only=audio_only,
                            save_metadata=save_metadata,
                            save_thumbnail=save_thumbnail,
                            reset_stop=False,
                        )
                    results[clean_url] = ok
                    if ok:
                        success_count += 1
                    else:
                        failed_count += 1
                except DownloadCancelledError:
                    raise
                except Exception as e:
                    self._emit_log(f"Error downloading {clean_url}: {e}", "error")
                    results[clean_url] = False
                    failed_count += 1

                if self.progress_callback:
                    self.progress_callback({
                        "status": "batch_item",
                        "current": idx,
                        "total": len(clean_items),
                        "downloaded": success_count,
                        "skipped": 0,
                        "failed": failed_count,
                    })

            self.last_run_summary = {
                "downloaded": success_count,
                "skipped": 0,
                "failed": failed_count,
                "total": len(clean_items),
                "cancelled": False,
            }
        except DownloadCancelledError:
            self.last_run_summary = {
                "downloaded": success_count,
                "skipped": 0,
                "failed": failed_count,
                "total": len(clean_items),
                "cancelled": True,
            }
            self._emit_log("Batch download stopped by user.", "warning")

        return results
