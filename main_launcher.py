#!/usr/bin/env python3
"""
TikTok Downloader Live Launcher (v3.0.0)

Like SendBlaster-style live desktop apps:
- Shows a fast startup splash screen.
- Connects to GitHub & PyPI on launch to sync the latest app UI/logic bundle
  and latest yt-dlp TikTok extractor into %LOCALAPPDATA%\\TikTokDownloader\\live.
- Falls back seamlessly to local cache or built-in offline seed if offline.
- Boots app.gui (or app.cli if CLI flags are passed) directly from the live folder.
"""

import json
import os
import queue
import shutil
import sys
import tempfile
import threading
import tkinter as tk
import traceback
import urllib.request
import zipfile
from tkinter import messagebox, ttk

# Ensure PyInstaller bundles all stdlib & 3rd-party modules used by dynamically loaded app & yt_dlp
import base64  # noqa: F401
import binascii  # noqa: F401
import calendar  # noqa: F401
import collections  # noqa: F401
import concurrent.futures  # noqa: F401
import csv  # noqa: F401
import ctypes  # noqa: F401
import datetime  # noqa: F401
import email.utils  # noqa: F401
import functools  # noqa: F401
import getpass  # noqa: F401
import gzip  # noqa: F401
import hashlib  # noqa: F401
import hmac  # noqa: F401
import html.parser  # noqa: F401
import http.cookiejar  # noqa: F401
import itertools  # noqa: F401
import logging  # noqa: F401
import math  # noqa: F401
import mimetypes  # noqa: F401
import pathlib  # noqa: F401
import platform  # noqa: F401
import random  # noqa: F401
import re  # noqa: F401
import shlex  # noqa: F401
import socket  # noqa: F401
import sqlite3  # noqa: F401
import ssl  # noqa: F401
import string  # noqa: F401
import subprocess  # noqa: F401
import time  # noqa: F401
import urllib.parse  # noqa: F401
import uuid  # noqa: F401
import webbrowser  # noqa: F401
import xml.dom.minidom  # noqa: F401
import xml.etree.ElementTree  # noqa: F401

import certifi  # noqa: F401
import curl_cffi  # noqa: F401
import customtkinter  # noqa: F401
import darkdetect  # noqa: F401
import imageio_ffmpeg  # noqa: F401
import PIL  # noqa: F401
import requests  # noqa: F401
import rich  # noqa: F401
import urllib3  # noqa: F401
import websockets  # noqa: F401

LAUNCHER_VERSION = "3.0.0"
GITHUB_OWNER = "jafferysteps"
GITHUB_REPO = "tiktok-downloader"
MANIFEST_URL = f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/main/live_manifest.json"
DEFAULT_APP_BUNDLE_URL = f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/main/dist_live/app_bundle.zip"
PYPI_YTDLP_URL = "https://pypi.org/pypi/yt-dlp/json"

USER_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".tiktok_downloader_config.json")


def get_live_root() -> str:
    local_app_data = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    root = os.path.join(local_app_data, "TikTokDownloader", "live")
    os.makedirs(root, exist_ok=True)
    return root


def get_user_proxy() -> str:
    env_proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or os.environ.get("ALL_PROXY")
    if env_proxy:
        return env_proxy.strip()
    if os.path.exists(USER_CONFIG_PATH):
        try:
            with open(USER_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return str(data.get("proxy") or "").strip()
        except Exception:
            pass
    return ""


def _http_get_bytes(url: str, proxy: str = "", timeout: float = 12.0) -> bytes:
    headers = {"User-Agent": f"TikTokDownloaderLauncher/{LAUNCHER_VERSION}"}
    try:
        from curl_cffi import requests as c_requests

        proxies = {"http": proxy, "https": proxy} if proxy else None
        resp = c_requests.get(url, headers=headers, proxies=proxies, timeout=timeout, allow_redirects=True)
        if resp.status_code == 200:
            return resp.content
    except Exception:
        pass

    if proxy:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        opener = urllib.request.build_opener()
    req = urllib.request.Request(url, headers=headers)
    with opener.open(req, timeout=timeout) as r:
        if r.status == 200:
            return r.read()
    raise RuntimeError(f"HTTP download failed for {url}")


def _extract_zip_atomic(zip_bytes: bytes, dest_dir: str) -> None:
    parent = os.path.dirname(dest_dir)
    os.makedirs(parent, exist_ok=True)
    staging = tempfile.mkdtemp(prefix="stage_", dir=parent)
    tmp_zip = os.path.join(staging, "bundle.zip")
    extract_dir = os.path.join(staging, "extracted")
    os.makedirs(extract_dir, exist_ok=True)

    try:
        with open(tmp_zip, "wb") as f:
            f.write(zip_bytes)
        with zipfile.ZipFile(tmp_zip, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimeError(f"Corrupted zip entry: {bad}")
            zf.extractall(extract_dir)

        backup_dir = dest_dir + ".bak"
        if os.path.exists(backup_dir):
            shutil.rmtree(backup_dir, ignore_errors=True)
        if os.path.exists(dest_dir):
            os.replace(dest_dir, backup_dir)
        os.replace(extract_dir, dest_dir)
        if os.path.exists(backup_dir):
            shutil.rmtree(backup_dir, ignore_errors=True)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _seed_offline_fallback(app_pkg_dir: str, ytdlp_pkg_dir: str, state: dict) -> dict:
    """Seeds from bundled fallback files inside EXE if live cache is empty."""
    meipass = getattr(sys, "_MEIPASS", None)
    if not meipass:
        return state
    seed_dir = os.path.join(meipass, "seed_live")
    if not os.path.isdir(seed_dir):
        return state

    seed_meta = {}
    meta_path = os.path.join(seed_dir, "seed_meta.json")
    if os.path.exists(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                seed_meta = json.load(f)
        except Exception:
            seed_meta = {}

    app_seed = os.path.join(seed_dir, "app_bundle.zip")
    if not os.path.exists(os.path.join(app_pkg_dir, "app", "__init__.py")) and os.path.exists(app_seed):
        with open(app_seed, "rb") as f:
            _extract_zip_atomic(f.read(), app_pkg_dir)
        state["app_rev"] = str(seed_meta.get("app_rev") or "seed")

    whl_seed = os.path.join(seed_dir, "yt_dlp.whl")
    if not os.path.exists(os.path.join(ytdlp_pkg_dir, "yt_dlp", "__init__.py")) and os.path.exists(whl_seed):
        with open(whl_seed, "rb") as f:
            _extract_zip_atomic(f.read(), ytdlp_pkg_dir)
        state["ytdlp_version"] = str(seed_meta.get("ytdlp_version") or "seed")

    return state


def sync_live_environment(status_cb=None) -> dict:
    """
    Syncs live app code and latest yt-dlp engine from GitHub & PyPI.
    Never blocks permanently or crashes if offline; always keeps a runnable fallback.
    """
    live_root = get_live_root()
    app_pkg_dir = os.path.join(live_root, "app_pkg")
    ytdlp_pkg_dir = os.path.join(live_root, "ytdlp_pkg")
    state_path = os.path.join(live_root, "state.json")

    state = {}
    if os.path.exists(state_path):
        try:
            with open(state_path, "r", encoding="utf-8") as f:
                state = json.load(f)
        except Exception:
            state = {}

    if status_cb:
        status_cb(0.15, "Checking local live cache...")
    state = _seed_offline_fallback(app_pkg_dir, ytdlp_pkg_dir, state)

    proxy = get_user_proxy()
    manifest = {}
    if status_cb:
        status_cb(0.30, "Connecting to GitHub live server...")

    try:
        raw_manifest = _http_get_bytes(MANIFEST_URL, proxy=proxy, timeout=6.0)
        manifest = json.loads(raw_manifest.decode("utf-8"))
        os.environ["TIKTOK_DL_LIVE_MANIFEST"] = raw_manifest.decode("utf-8")
    except Exception:
        manifest = {}

    # 1. Sync live app code bundle
    remote_app_rev = str(manifest.get("app_rev") or "").strip()
    bundle_url = str(manifest.get("app_bundle_url") or DEFAULT_APP_BUNDLE_URL).strip()
    if remote_app_rev and (
        remote_app_rev != state.get("app_rev")
        or not os.path.exists(os.path.join(app_pkg_dir, "app", "__init__.py"))
    ):
        try:
            if status_cb:
                status_cb(0.50, f"Loading live app update ({remote_app_rev})...")
            bundle_bytes = _http_get_bytes(bundle_url, proxy=proxy, timeout=15.0)
            _extract_zip_atomic(bundle_bytes, app_pkg_dir)
            state["app_rev"] = remote_app_rev
        except Exception:
            pass

    # 2. Sync latest yt-dlp extractor wheel (auto-latest from PyPI or fallback URL from manifest)
    ytdlp_mode = str(manifest.get("ytdlp_mode") or "auto_latest")
    target_yt_ver = str(manifest.get("ytdlp_version") or "").strip()
    target_yt_url = str(manifest.get("ytdlp_whl_url") or "").strip()

    if ytdlp_mode == "auto_latest":
        try:
            if status_cb:
                status_cb(0.68, "Checking latest TikTok extractor engine...")
            pypi_raw = _http_get_bytes(PYPI_YTDLP_URL, proxy=proxy, timeout=5.0)
            pypi_data = json.loads(pypi_raw.decode("utf-8"))
            pypi_ver = str(pypi_data.get("info", {}).get("version") or "").strip()
            wheels = [u for u in pypi_data.get("urls", []) if u.get("packagetype") == "bdist_wheel"]
            if pypi_ver and wheels:
                target_yt_ver = pypi_ver
                target_yt_url = wheels[0]["url"]
        except Exception:
            pass

    if target_yt_ver and target_yt_url and (
        target_yt_ver != state.get("ytdlp_version")
        or not os.path.exists(os.path.join(ytdlp_pkg_dir, "yt_dlp", "__init__.py"))
    ):
        try:
            if status_cb:
                status_cb(0.82, f"Updating TikTok engine to {target_yt_ver}...")
            whl_bytes = _http_get_bytes(target_yt_url, proxy=proxy, timeout=25.0)
            _extract_zip_atomic(whl_bytes, ytdlp_pkg_dir)
            state["ytdlp_version"] = target_yt_ver
        except Exception:
            pass

    try:
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except Exception:
        pass

    if status_cb:
        status_cb(1.0, "Ready! Launching application...")

    return {
        "app_pkg_dir": app_pkg_dir,
        "ytdlp_pkg_dir": ytdlp_pkg_dir,
        "state": state,
        "manifest": manifest,
    }


def run_with_splash() -> dict:
    """Displays a fast live-sync splash window while syncing code & extractor."""
    result_holder = {}
    q = queue.Queue()

    root = tk.Tk()
    root.title("TikTok Downloader — Live Sync")
    root.configure(bg="#0f172a")
    root.resizable(False, False)

    w, h = 440, 175
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")

    title_lbl = tk.Label(
        root,
        text="TikTok Downloader Live",
        font=("Segoe UI", 15, "bold"),
        fg="#f8fafc",
        bg="#0f172a",
    )
    title_lbl.pack(pady=(24, 6))

    status_lbl = tk.Label(
        root,
        text="Connecting to live server...",
        font=("Segoe UI", 10),
        fg="#94a3b8",
        bg="#0f172a",
    )
    status_lbl.pack(pady=(0, 14))

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Live.Horizontal.TProgressbar", troughcolor="#1e293b", background="#fe2c55", thickness=10)

    pbar = ttk.Progressbar(root, style="Live.Horizontal.TProgressbar", length=360, mode="determinate", maximum=1.0)
    pbar.pack(pady=(0, 10))
    pbar["value"] = 0.08

    ver_lbl = tk.Label(
        root,
        text=f"Launcher v{LAUNCHER_VERSION}",
        font=("Segoe UI", 8),
        fg="#64748b",
        bg="#0f172a",
    )
    ver_lbl.pack()

    def status_cb(pct: float, msg: str):
        q.put(("progress", (pct, msg)))

    def worker():
        try:
            res = sync_live_environment(status_cb=status_cb)
            q.put(("done", res))
        except Exception as exc:
            q.put(("error", f"{exc}\n{traceback.format_exc()}"))

    def poll():
        try:
            while True:
                kind, payload = q.get_nowait()
                if kind == "progress":
                    pct, msg = payload
                    pbar["value"] = pct
                    status_lbl.configure(text=msg)
                elif kind == "done":
                    result_holder["res"] = payload
                    root.destroy()
                    return
                elif kind == "error":
                    result_holder["error"] = payload
                    root.destroy()
                    return
        except queue.Empty:
            pass
        root.after(50, poll)

    threading.Thread(target=worker, daemon=True).start()
    root.after(50, poll)
    root.mainloop()
    return result_holder


def entry():
    is_cli = len(sys.argv) > 1 and "--gui" not in sys.argv and "-g" not in sys.argv

    if is_cli:
        sync_res = sync_live_environment()
    else:
        boot = run_with_splash()
        if "error" in boot:
            messagebox.showerror("Startup Error", f"Failed to initialize TikTok Downloader:\n\n{boot['error'][:800]}")
            sys.exit(1)
        sync_res = boot.get("res") or {}

    # Mount live packages at highest priority in sys.path
    for p in (sync_res.get("ytdlp_pkg_dir"), sync_res.get("app_pkg_dir")):
        if p and os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)

    # Also support running directly from source repo if live cache isn't present
    current_dir = os.path.dirname(os.path.abspath(__file__))
    if current_dir not in sys.path:
        sys.path.append(current_dir)

    try:
        if is_cli:
            from app.cli import main
            main()
        else:
            from app.gui import launch_gui
            launch_gui()
    except Exception:
        tb = traceback.format_exc()
        messagebox.showerror("Application Error", f"An unexpected error occurred:\n\n{tb[:1200]}")
        sys.exit(1)


if __name__ == "__main__":
    entry()
