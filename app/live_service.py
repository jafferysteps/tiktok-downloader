"""
Live configuration loader and 1-click self-updater backed by GitHub.
"""

import json
import os
import subprocess
import sys
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

from app.config import (
    APP_VERSION,
    DIRECT_DOWNLOAD_URL,
    MANIFEST_URL,
    RELEASES_API_URL,
)


def parse_version(version_str: str) -> Tuple[int, ...]:
    """Parses a version string like 'v2.0.1' into an integer tuple (2, 0, 1)."""
    clean = version_str.strip().lstrip("vV")
    parts = []
    for part in clean.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) or (0,)


def is_newer_version(remote_ver: str, current_ver: str = APP_VERSION) -> bool:
    """Returns True if remote_ver is strictly newer than current_ver."""
    if not remote_ver:
        return False
    return parse_version(remote_ver) > parse_version(current_ver)


def _http_get_json(url: str, proxy: Optional[str] = None, timeout: float = 6.0) -> Optional[Dict[str, Any]]:
    """Fetches JSON over HTTPS using curl_cffi or urllib fallback."""
    headers = {
        "User-Agent": f"TikTokDownloader/{APP_VERSION}",
        "Accept": "application/json",
    }
    try:
        from curl_cffi import requests

        proxies = {"http": proxy, "https": proxy} if proxy else None
        resp = requests.get(url, headers=headers, proxies=proxies, timeout=timeout)
        if resp.status_code == 200 and resp.content:
            return resp.json()
    except Exception:
        pass

    try:
        if proxy:
            proxy_handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
            opener = urllib.request.build_opener(proxy_handler)
        else:
            opener = urllib.request.build_opener()
        req = urllib.request.Request(url, headers=headers)
        with opener.open(req, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except Exception:
        pass
    return None


def fetch_live_config(proxy: Optional[str] = None, timeout: float = 6.0) -> Dict[str, Any]:
    """
    Loads the live manifest from GitHub and checks GitHub Releases for newer builds.
    Always returns a structured dict without raising exceptions.
    """
    result: Dict[str, Any] = {
        "reachable": False,
        "current_version": APP_VERSION,
        "latest_version": APP_VERSION,
        "update_available": False,
        "download_url": DIRECT_DOWNLOAD_URL,
        "release_notes": "",
        "announcement": "",
        "impersonate_profiles": None,
        "video_format": None,
        "bug_report_email": "",
        "bug_report_webhook": "",
    }

    manifest = _http_get_json(MANIFEST_URL, proxy=proxy, timeout=timeout)
    if isinstance(manifest, dict):
        result["reachable"] = True
        result["latest_version"] = str(manifest.get("latest_version") or APP_VERSION)
        result["download_url"] = str(manifest.get("download_url") or DIRECT_DOWNLOAD_URL)
        result["release_notes"] = str(manifest.get("release_notes") or "")
        result["announcement"] = str(manifest.get("announcement") or "")
        if isinstance(manifest.get("impersonate_profiles"), list) and manifest["impersonate_profiles"]:
            result["impersonate_profiles"] = manifest["impersonate_profiles"]
        if manifest.get("video_format"):
            result["video_format"] = str(manifest["video_format"])
        if manifest.get("bug_report_email"):
            result["bug_report_email"] = str(manifest["bug_report_email"]).strip()
        if manifest.get("bug_report_webhook"):
            result["bug_report_webhook"] = str(manifest["bug_report_webhook"]).strip()

    release = _http_get_json(RELEASES_API_URL, proxy=proxy, timeout=timeout)
    if isinstance(release, dict) and release.get("tag_name"):
        result["reachable"] = True
        rel_ver = str(release["tag_name"]).lstrip("vV")
        if is_newer_version(rel_ver, result["latest_version"]):
            result["latest_version"] = rel_ver
        if release.get("body") and not result["release_notes"]:
            result["release_notes"] = str(release["body"]).strip()
        for asset in release.get("assets", []):
            name = str(asset.get("name", "")).lower()
            if name.endswith(".exe") and asset.get("browser_download_url"):
                result["download_url"] = asset["browser_download_url"]
                break

    result["update_available"] = is_newer_version(result["latest_version"], APP_VERSION)
    return result


def download_and_apply_update(
    download_url: str,
    progress_cb: Optional[Callable[[float, str], None]] = None,
    proxy: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Downloads the latest release executable (when running frozen) and schedules
    an automatic atomic swap + restart. In source mode, upgrades yt-dlp/curl-cffi.
    """
    if not getattr(sys, "frozen", False):
        # Running from Python source: upgrade yt-dlp & curl-cffi cleanly
        try:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
            if progress_cb:
                progress_cb(0.4, "Upgrading extractor packages (yt-dlp, curl-cffi)...")
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp", "curl-cffi", "--quiet"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
                timeout=120,
                check=False,
            )
            if progress_cb:
                progress_cb(1.0, "Packages upgraded!")
            return {
                "success": True,
                "restart_required": False,
                "message": "Extractor packages updated! If you want the latest app source, run 'git pull' or download the release EXE.",
            }
        except Exception as e:
            return {"success": False, "restart_required": False, "message": f"Update error: {e}"}

    exe_path = os.path.abspath(sys.executable)
    exe_dir = os.path.dirname(exe_path)
    staged_path = os.path.join(exe_dir, "TikTokDownloader_new.exe")
    updater_bat = os.path.join(exe_dir, "_apply_update.bat")

    try:
        from curl_cffi import requests

        proxies = {"http": proxy, "https": proxy} if proxy else None
        if progress_cb:
            progress_cb(0.05, "Connecting to GitHub Release...")

        resp = requests.get(download_url, proxies=proxies, stream=True, timeout=120, allow_redirects=True)
        if resp.status_code != 200:
            return {"success": False, "restart_required": False, "message": f"Download returned HTTP {resp.status_code}"}

        total_size = int(resp.headers.get("content-length") or 0)
        downloaded = 0

        with open(staged_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 128):
                if not chunk:
                    continue
                f.write(chunk)
                downloaded += len(chunk)
                if progress_cb and total_size > 0:
                    pct = min(0.95, downloaded / total_size)
                    mb_done = downloaded / (1024 * 1024)
                    mb_tot = total_size / (1024 * 1024)
                    progress_cb(pct, f"Downloading update: {mb_done:.1f} / {mb_tot:.1f} MB")

        # Validate PE binary header and reasonable minimum size (>5 MB)
        if not os.path.exists(staged_path) or os.path.getsize(staged_path) < 5 * 1024 * 1024:
            if os.path.exists(staged_path):
                os.remove(staged_path)
            return {"success": False, "restart_required": False, "message": "Downloaded update file was incomplete or invalid."}

        with open(staged_path, "rb") as f:
            magic = f.read(2)
        if magic != b"MZ":
            os.remove(staged_path)
            return {"success": False, "restart_required": False, "message": "Downloaded file is not a valid Windows executable."}

        pid = os.getpid()
        bat_content = (
            "@echo off\n"
            "setlocal\n"
            f'set "PID={pid}"\n'
            f'set "TARGET={exe_path}"\n'
            f'set "STAGED={staged_path}"\n'
            ":waitloop\n"
            'tasklist /FI "PID eq %PID%" 2>NUL | find /I "%PID%" >NUL\n'
            "if not errorlevel 1 (\n"
            "    timeout /t 1 /nobreak >NUL\n"
            "    goto waitloop\n"
            ")\n"
            "timeout /t 1 /nobreak >NUL\n"
            'move /y "%STAGED%" "%TARGET%" >NUL 2>&1\n'
            'if exist "%TARGET%" (\n'
            '    start "" "%TARGET%"\n'
            ")\n"
            'del "%~f0"\n'
        )
        with open(updater_bat, "w", encoding="utf-8") as f:
            f.write(bat_content)

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        subprocess.Popen(["cmd.exe", "/c", updater_bat], creationflags=creation_flags, close_fds=True)

        if progress_cb:
            progress_cb(1.0, "Restarting to apply update...")

        return {
            "success": True,
            "restart_required": True,
            "message": "Update downloaded! The app will restart automatically.",
        }
    except Exception as e:
        if os.path.exists(staged_path):
            try:
                os.remove(staged_path)
            except Exception:
                pass
        return {"success": False, "restart_required": False, "message": f"Update failed: {e}"}
