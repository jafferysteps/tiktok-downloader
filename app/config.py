"""
Application configuration, constants, and persistent user preferences.
"""

import json
import os
from typing import Any, Dict

APP_NAME = "TikTok Downloader"
APP_VERSION = "3.0.0"
APP_REV = "3.0.0-1"

GITHUB_OWNER = "jafferysteps"
GITHUB_REPO = "tiktok-downloader"
GITHUB_REPO_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
MANIFEST_URL = f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/main/live_manifest.json"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
DIRECT_DOWNLOAD_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest/download/TikTokDownloader.exe"

DEFAULT_IMPERSONATE_PROFILES = ["chrome124", "chrome131", "chrome120", "edge101"]
DEFAULT_VIDEO_FORMAT = (
    "best[vcodec^=h264][acodec!=none]/"
    "bestvideo[vcodec^=h264]+bestaudio/"
    "best[acodec!=none]/"
    "bestvideo+bestaudio/"
    "best"
)

USER_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".tiktok_downloader_config.json")


def get_default_settings() -> Dict[str, Any]:
    """Returns default persisted settings."""
    return {
        "output_dir": "",
        "proxy": "",
        "appearance": "Dark",
        "bug_report_email": "",
        "auto_report_errors": True,
        "auto_check_updates": True,
    }


def load_user_settings() -> Dict[str, Any]:
    """Loads user settings from disk safely."""
    settings = get_default_settings()
    if os.path.exists(USER_CONFIG_PATH):
        try:
            with open(USER_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                settings.update(data)
        except Exception:
            pass
    return settings


def save_user_settings(settings: Dict[str, Any]) -> bool:
    """Persists user settings to disk safely."""
    try:
        merged = get_default_settings()
        merged.update(settings)
        with open(USER_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2)
        return True
    except Exception:
        return False
