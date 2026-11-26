# TikTok Video & Account Downloader 🎵 (v3.0.0 Live Edition)

A SendBlaster-style **Live Bootstrapping Desktop App** for Windows:
- Connects to GitHub & PyPI on every launch to automatically load the **latest app UI/fixes** and the **latest `yt-dlp` TikTok extractor** into `%LOCALAPPDATA%\TikTokDownloader\live`.
- Includes an **offline fallback cache** so it still starts and works even when internet is slow or unavailable.

---

## ⬇️ 1-Click Direct Download (For Team Members)

No Python, no ZIP extraction, and no manual updates required!

- **[Download TikTokDownloader.exe (v3.0.0 Live Launcher)](https://github.com/jafferysteps/tiktok-downloader/releases/latest/download/TikTokDownloader.exe)**

Just download `TikTokDownloader.exe` and double-click to run!

---

## ✨ Key Features

- **🔄 Always Live & Self-Syncing**: Syncs live app updates (`dist_live/app_bundle.zip`), TikTok extractor updates (`yt-dlp`), and shared settings (`live_manifest.json`) automatically at launch.
- **⚡ Smart Auto-Detect**: Paste any video link or `@username` and it automatically detects Video vs Account mode.
- **👤 Complete Account Archiving & Bulk Downloads**:
  - Download all videos or Latest 10 / 25 / 50 / 100.
  - Built-in retry recovery and duplicate skipping (`archive.txt`).
  - Batch tab supports mixed video URLs, short links (`vm.tiktok.com`, `vt.tiktok.com`), and `@usernames`.
- **🛑 Stop Download Button**: Halt any single, account, or batch download immediately without closing the app.
- **🔊 Windows-Ready Audio**: Normalizes TikTok HE-AACv2 tracks to standard AAC LC 192kbps so videos always play with sound in Windows Media Player, Premiere, and CapCut.
- **🐞 Bug & Error Reporting**: Built-in `Report Bug` button and automatic error reporting with diagnostics.
- **🌐 Proxy / VPN Diagnostics**: Test TikTok connectivity in 1 click and configure HTTP/SOCKS5 proxies if your ISP blocks TikTok.

---

## 🛠️ Updating Live App Code (For Maintainers)

Whenever you edit `app/*.py`, run:
```powershell
python build_live_bundle.py
```
Bump `"app_rev"` in `live_manifest.json` and push to `main` — every teammate's app automatically pulls the update on next launch!

Run unit tests:
```powershell
python -m unittest discover tests
```
