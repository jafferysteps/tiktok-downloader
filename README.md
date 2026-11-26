# TikTok Video & Account Downloader 🎵

A modern, standalone Windows desktop application to download **individual TikTok videos**, **complete user profiles/accounts**, or **bulk URL lists** with zero watermarks and crystal-clear normalized audio.

---

## ⬇️ 1-Click Standalone Download (For Team Members)

No Python, no ZIP extraction, and no setup required!

- **[Download TikTokDownloader.exe (Latest Release)](https://github.com/jafferysteps/tiktok-downloader/releases/latest/download/TikTokDownloader.exe)**

Just download `TikTokDownloader.exe` and double-click to run!

---

## ✨ Key Features

- **⚡ Smart Auto-Detect**: Paste any video link or `@username` and it automatically detects Video vs Account mode.
- **👤 Complete Account Archiving & Bulk Downloads**:
  - Download all videos or Latest 10 / 25 / 50 / 100.
  - Built-in retry recovery and duplicate skipping (`archive.txt`).
  - Batch tab supports mixed video URLs, short links (`vm.tiktok.com`, `vt.tiktok.com`), and `@usernames`.
- **🛑 Stop Download Button**: Pause/halt any single, account, or batch download immediately without closing the app.
- **🔊 Windows-Ready Audio**: Automatically normalizes TikTok HE-AACv2 tracks to standard AAC LC 192kbps so videos always play with sound in Windows Media Player, Premiere, and CapCut.
- **🔄 Live Sync & Auto-Updater**: Checks [`live_manifest.json`](live_manifest.json) and GitHub Releases on every launch to stay up-to-date automatically and offer 1-click in-app updates.
- **🐞 Bug & Error Reporting**: Built-in `Report Bug` button and automatic error reporting with diagnostics.
- **🌐 Proxy / VPN Diagnostics**: Test TikTok connectivity in 1 click and configure HTTP/SOCKS5 proxies if your ISP blocks TikTok.

---

## 🛠️ Running From Source (Optional)

```powershell
pip install -r requirements.txt
python main.py
```

Run tests:
```powershell
python -m unittest discover tests
```
