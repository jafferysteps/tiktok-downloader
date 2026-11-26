#!/usr/bin/env python3
"""
Builds the lightweight live app bundle (dist_live/app_bundle.zip) from app/*.py
and prepares seed_live/ (offline fallback seed for PyInstaller EXE builds).
"""

import json
import os
import urllib.request
import zipfile

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(ROOT_DIR, "app")
DIST_LIVE_DIR = os.path.join(ROOT_DIR, "dist_live")
SEED_LIVE_DIR = os.path.join(ROOT_DIR, "seed_live")
MANIFEST_PATH = os.path.join(ROOT_DIR, "live_manifest.json")


def build_app_bundle() -> str:
    os.makedirs(DIST_LIVE_DIR, exist_ok=True)
    bundle_path = os.path.join(DIST_LIVE_DIR, "app_bundle.zip")

    with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(APP_DIR):
            if "__pycache__" in root:
                continue
            for fn in sorted(files):
                if fn.endswith(".py"):
                    full_path = os.path.join(root, fn)
                    rel_path = os.path.relpath(full_path, ROOT_DIR)
                    zf.write(full_path, rel_path)

    print(f"Built {bundle_path} ({os.path.getsize(bundle_path)} bytes)")
    return bundle_path


def prepare_seed_live(bundle_path: str) -> None:
    os.makedirs(SEED_LIVE_DIR, exist_ok=True)
    seed_bundle = os.path.join(SEED_LIVE_DIR, "app_bundle.zip")
    with open(bundle_path, "rb") as src, open(seed_bundle, "wb") as dst:
        dst.write(src.read())

    seed_whl = os.path.join(SEED_LIVE_DIR, "yt_dlp.whl")
    if not os.path.exists(seed_whl) or os.path.getsize(seed_whl) < 1024 * 1024:
        print("Downloading latest yt-dlp wheel for offline seed...")
        with urllib.request.urlopen("https://pypi.org/pypi/yt-dlp/json", timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
        ver = data["info"]["version"]
        whl_url = [u for u in data["urls"] if u["packagetype"] == "bdist_wheel"][0]["url"]
        urllib.request.urlretrieve(whl_url, seed_whl)
        print(f"Cached yt-dlp {ver} wheel at {seed_whl} ({os.path.getsize(seed_whl)} bytes)")

        if os.path.exists(MANIFEST_PATH):
            with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
                manifest = json.load(f)
            manifest["ytdlp_version"] = ver
            manifest["ytdlp_whl_url"] = whl_url
            with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2)
                f.write("\n")

    seed_meta = {"app_rev": "", "ytdlp_version": ""}
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            m = json.load(f)
        seed_meta["app_rev"] = str(m.get("app_rev") or "")
        seed_meta["ytdlp_version"] = str(m.get("ytdlp_version") or "")
    with open(os.path.join(SEED_LIVE_DIR, "seed_meta.json"), "w", encoding="utf-8") as f:
        json.dump(seed_meta, f, indent=2)


if __name__ == "__main__":
    bundle = build_app_bundle()
    prepare_seed_live(bundle)
