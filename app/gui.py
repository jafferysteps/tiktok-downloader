"""
Modern Desktop Graphical User Interface (GUI) for TikTok Downloader.
Features Smart Auto-Detect, Account Archiver, Batch Downloader, Stop Control,
Live GitHub Config/Auto-Updater, Proxy/VPN Diagnostics, and Bug Email Reporting.
"""

import os
import queue
import threading
import webbrowser
from tkinter import filedialog, messagebox
from typing import List, Optional

import customtkinter as ctk

from app.bug_reporter import send_bug_report
from app.config import (
    APP_REV,
    APP_VERSION,
    GITHUB_REPO_URL,
    load_user_settings,
    save_user_settings,
)
import yt_dlp.version as ytdlp_ver
from app.downloader import (
    TikTokDownloader,
    detect_target_type,
    get_default_download_dir,
)
from app.live_service import download_and_apply_update, fetch_live_config

ctk.set_default_color_theme("blue")


class ModernTikTokDownloaderGUI(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.settings = load_user_settings()
        ctk.set_appearance_mode(self.settings.get("appearance") or "Dark")

        self.title(f"TikTok Downloader v{APP_VERSION} - Single Video & Account Archiver")
        self.geometry("860x730")
        self.minsize(780, 640)

        self.event_queue: queue.Queue = queue.Queue()
        self.is_downloading = False
        self.download_thread: Optional[threading.Thread] = None
        self.log_history: List[str] = []
        self.live_config: dict = {}
        self._last_auto_reported_error: str = ""

        # Guaranteed user-writable download directory
        saved_dir = (self.settings.get("output_dir") or "").strip()
        if saved_dir and self._is_dir_writable(saved_dir):
            self.output_dir = os.path.abspath(saved_dir)
        else:
            self.output_dir = get_default_download_dir()

        self._setup_downloader()
        self._build_ui()

        self.after(100, self._process_event_queue)
        if self.settings.get("auto_check_updates", True):
            self.after(400, self._check_live_updates_async)

    @staticmethod
    def _is_dir_writable(path: str) -> bool:
        try:
            os.makedirs(path, exist_ok=True)
            test_file = os.path.join(path, ".write_test")
            with open(test_file, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(test_file)
            return True
        except Exception:
            return False

    def _setup_downloader(self):
        def progress_cb(status_dict):
            self.event_queue.put(("progress", status_dict))

        def log_cb(msg, level):
            self.event_queue.put(("log", (msg, level)))

        self.downloader = TikTokDownloader(
            base_output_dir=self.output_dir,
            progress_callback=progress_cb,
            log_callback=log_cb,
            proxy=(self.settings.get("proxy") or "").strip() or None,
        )

    def _persist_settings(self):
        self.settings["output_dir"] = self.output_dir
        if hasattr(self, "proxy_var"):
            self.settings["proxy"] = self.proxy_var.get().strip()
        if hasattr(self, "email_var"):
            self.settings["bug_report_email"] = self.email_var.get().strip()
        if hasattr(self, "auto_report_var"):
            self.settings["auto_report_errors"] = bool(self.auto_report_var.get())
        save_user_settings(self.settings)

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # 1. Header Frame
        header_frame = ctk.CTkFrame(self, corner_radius=10, fg_color=("#f1f5f9", "#1e293b"))
        header_frame.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        header_frame.grid_columnconfigure(0, weight=1)

        title_label = ctk.CTkLabel(
            header_frame,
            text=f"🎵 TikTok Video & Account Downloader  (v{APP_VERSION})",
            font=ctk.CTkFont(family="Segoe UI", size=19, weight="bold"),
        )
        title_label.grid(row=0, column=0, sticky="w", padx=16, pady=(10, 2))

        self.subtitle_label = ctk.CTkLabel(
            header_frame,
            text="Download individual videos, accounts, or batches • Live synced & auto-updating",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=("gray50", "gray70"),
        )
        self.subtitle_label.grid(row=1, column=0, sticky="w", padx=16, pady=(0, 10))

        header_btns = ctk.CTkFrame(header_frame, fg_color="transparent")
        header_btns.grid(row=0, column=1, rowspan=2, sticky="e", padx=14)

        self.report_bug_btn = ctk.CTkButton(
            header_btns,
            text="🐞 Report Bug",
            width=110,
            height=32,
            fg_color=("#475569", "#334155"),
            hover_color=("#334155", "#1e293b"),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._manual_report_bug,
        )
        self.report_bug_btn.pack(side="left", padx=(0, 8))

        open_folder_btn = ctk.CTkButton(
            header_btns,
            text="📂 Open Downloads",
            width=140,
            height=32,
            fg_color=("#3b82f6", "#2563eb"),
            hover_color=("#2563eb", "#1d4ed8"),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._open_output_folder,
        )
        open_folder_btn.pack(side="left")

        # 1b. Live Update / Announcement Banner (hidden until triggered)
        self.update_banner = ctk.CTkFrame(self, corner_radius=8, fg_color=("#dbeafe", "#172554"))
        self.update_banner.grid_columnconfigure(0, weight=1)
        self.update_banner_label = ctk.CTkLabel(
            self.update_banner,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            anchor="w",
        )
        self.update_banner_label.grid(row=0, column=0, sticky="w", padx=14, pady=8)

        self.update_action_btn = ctk.CTkButton(
            self.update_banner,
            text="🔄 Update & Restart Now",
            width=170,
            height=28,
            fg_color=("#16a34a", "#15803d"),
            hover_color=("#15803d", "#166534"),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._apply_live_update,
        )
        self.update_action_btn.grid(row=0, column=1, sticky="e", padx=12, pady=6)
        self.update_banner.grid_remove()

        # 2. Main Tabview
        self.tabview = ctk.CTkTabview(self, corner_radius=10)
        self.tabview.grid(row=2, column=0, sticky="nsew", padx=16, pady=6)

        self.tab_quick = self.tabview.add("⚡ Quick Download")
        self.tab_account = self.tabview.add("👤 Account Archiver")
        self.tab_batch = self.tabview.add("📋 Batch URLs")
        self.tab_settings = self.tabview.add("⚙ Settings & Updates")

        self._build_quick_tab()
        self._build_account_tab()
        self._build_batch_tab()
        self._build_settings_tab()

        # 3. Bottom Status, Stop Button & Progress Frame
        bottom_frame = ctk.CTkFrame(self, corner_radius=10, fg_color=("#f1f5f9", "#1e293b"))
        bottom_frame.grid(row=3, column=0, sticky="ew", padx=16, pady=(6, 14))
        bottom_frame.grid_columnconfigure(0, weight=1)

        prog_row = ctk.CTkFrame(bottom_frame, fg_color="transparent")
        prog_row.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(10, 4))
        prog_row.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(prog_row, height=12, corner_radius=6)
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.progress_bar.set(0.0)

        self.stop_btn = ctk.CTkButton(
            prog_row,
            text="🛑 Stop Download",
            width=145,
            height=32,
            corner_radius=6,
            fg_color=("#dc2626", "#b91c1c"),
            hover_color=("#b91c1c", "#991b1b"),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            state="disabled",
            command=self._stop_download,
        )
        self.stop_btn.grid(row=0, column=1, sticky="e")

        self.status_label = ctk.CTkLabel(
            bottom_frame,
            text="Ready to download",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            anchor="w",
        )
        self.status_label.grid(row=1, column=0, sticky="w", padx=16, pady=(0, 4))

        self.speed_label = ctk.CTkLabel(
            bottom_frame,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=("gray50", "gray70"),
            anchor="e",
        )
        self.speed_label.grid(row=1, column=1, sticky="e", padx=16, pady=(0, 4))

        self.log_box = ctk.CTkTextbox(
            bottom_frame,
            height=85,
            corner_radius=8,
            font=ctk.CTkFont(family="Consolas", size=10),
            wrap="word",
        )
        self.log_box.grid(row=2, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 12))

    # ==================== QUICK DOWNLOAD TAB ====================
    def _build_quick_tab(self):
        self.tab_quick.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(self.tab_quick, corner_radius=8)
        card.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="Enter or paste any TikTok URL or @username:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(12, 6))

        entry_row = ctk.CTkFrame(card, fg_color="transparent")
        entry_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))
        entry_row.grid_columnconfigure(0, weight=1)

        self.quick_input_var = ctk.StringVar()
        self.quick_input_var.trace_add("write", self._on_quick_input_changed)

        self.quick_entry = ctk.CTkEntry(
            entry_row,
            textvariable=self.quick_input_var,
            placeholder_text="e.g. https://www.tiktok.com/@user/video/12345678 or @charlidamelio",
            height=38,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.quick_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        paste_btn = ctk.CTkButton(
            entry_row,
            text="📋 Paste",
            width=90,
            height=38,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=lambda: self._paste_to_var(self.quick_input_var),
        )
        paste_btn.grid(row=0, column=1)

        self.detect_badge = ctk.CTkLabel(
            card,
            text="Waiting for input...",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=("gray50", "gray70"),
        )
        self.detect_badge.grid(row=2, column=0, sticky="w", padx=12, pady=(0, 10))

        opts_frame = ctk.CTkFrame(self.tab_quick, corner_radius=8)
        opts_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 12))
        opts_frame.grid_columnconfigure(0, weight=1)

        self.quick_audio_var = ctk.BooleanVar(value=False)
        self.quick_meta_var = ctk.BooleanVar(value=False)

        ctk.CTkSwitch(
            opts_frame,
            text="Extract Audio Only (MP3)",
            variable=self.quick_audio_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=12)

        ctk.CTkSwitch(
            opts_frame,
            text="Save Metadata (.json)",
            variable=self.quick_meta_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).grid(row=0, column=1, sticky="w", padx=16, pady=12)

        self.quick_download_btn = ctk.CTkButton(
            self.tab_quick,
            text="🚀 Download Now",
            height=46,
            corner_radius=8,
            fg_color="#fe2c55",
            hover_color="#e02447",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            command=self._start_quick_download,
        )
        self.quick_download_btn.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))

    def _on_quick_input_changed(self, *args):
        val = self.quick_input_var.get().strip()
        if not val:
            self.detect_badge.configure(text="Waiting for input...", text_color=("gray50", "gray70"))
            return
        target_type = detect_target_type(val)
        if target_type == "video":
            self.detect_badge.configure(
                text="✔ Detected: Individual TikTok Video (Full HD / No Watermark)",
                text_color=("#16a34a", "#22c55e"),
            )
        elif target_type == "account":
            self.detect_badge.configure(
                text="✔ Detected: TikTok Account Profile (Downloads All Videos)",
                text_color=("#2563eb", "#38bdf8"),
            )
        else:
            self.detect_badge.configure(
                text="ℹ Standard URL / Handle detected",
                text_color=("gray50", "gray70"),
            )

    def _safe_clipboard_get(self) -> str:
        try:
            return self.clipboard_get().strip()
        except Exception:
            return ""

    def _paste_to_var(self, target_var: ctk.StringVar):
        val = self._safe_clipboard_get()
        if val:
            target_var.set(val)

    def _start_quick_download(self):
        raw_val = self.quick_input_var.get().strip()
        if not raw_val:
            messagebox.showwarning("Empty Input", "Please enter or paste a TikTok URL or @username.")
            return

        target_type = detect_target_type(raw_val)
        audio_only = self.quick_audio_var.get()
        save_meta = self.quick_meta_var.get()

        self._set_busy(True)

        def worker():
            try:
                if target_type == "account":
                    self.event_queue.put(("status", f"Archiving account: {raw_val}..."))
                    success = self.downloader.download_account(
                        account_input=raw_val,
                        audio_only=audio_only,
                        save_metadata=save_meta,
                    )
                    self.event_queue.put(("done", (f"Account {raw_val}", success, self.downloader.last_run_summary)))
                else:
                    self.event_queue.put(("status", "Downloading video..."))
                    success = self.downloader.download_single(
                        url=raw_val,
                        audio_only=audio_only,
                        save_metadata=save_meta,
                    )
                    self.event_queue.put(("done", ("Video", success, self.downloader.last_run_summary)))
            except Exception as e:
                self.event_queue.put(("error", str(e)))

        self.download_thread = threading.Thread(target=worker, daemon=True)
        self.download_thread.start()

    # ==================== ACCOUNT ARCHIVER TAB ====================
    def _build_account_tab(self):
        self.tab_account.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(self.tab_account, corner_radius=8)
        card.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="TikTok Account Handle or Profile Link:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(12, 6))

        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))
        row1.grid_columnconfigure(0, weight=1)

        self.account_input_var = ctk.StringVar()
        ctk.CTkEntry(
            row1,
            textvariable=self.account_input_var,
            placeholder_text="e.g. @khaby.lame or https://www.tiktok.com/@charlidamelio",
            height=38,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            row1,
            text="📋 Paste",
            width=90,
            height=38,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=lambda: self._paste_to_var(self.account_input_var),
        ).grid(row=0, column=1)

        opts_card = ctk.CTkFrame(self.tab_account, corner_radius=8)
        opts_card.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 12))
        opts_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            opts_card,
            text="Download Quantity:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))

        self.account_mode_var = ctk.StringVar(value="All Videos")
        mode_segmented = ctk.CTkSegmentedButton(
            opts_card,
            values=["All Videos", "Latest 10", "Latest 25", "Latest 50", "Latest 100"],
            command=self._on_account_mode_change,
        )
        mode_segmented.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 10))
        mode_segmented.set("All Videos")

        switches_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        switches_row.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 12))

        self.acc_archive_var = ctk.BooleanVar(value=True)
        self.acc_audio_var = ctk.BooleanVar(value=False)
        self.acc_meta_var = ctk.BooleanVar(value=False)

        ctk.CTkSwitch(
            switches_row,
            text="Skip Already Downloaded (Archive)",
            variable=self.acc_archive_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="left", padx=(0, 16))

        ctk.CTkSwitch(
            switches_row,
            text="Audio Only (MP3)",
            variable=self.acc_audio_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="left", padx=(0, 16))

        ctk.CTkSwitch(
            switches_row,
            text="Save Info (.json)",
            variable=self.acc_meta_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="left")

        self.acc_download_btn = ctk.CTkButton(
            self.tab_account,
            text="📦 Start Complete Account Archiving",
            height=46,
            corner_radius=8,
            fg_color="#06b6d4",
            hover_color="#0891b2",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            command=self._start_account_archiving,
        )
        self.acc_download_btn.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))

    def _on_account_mode_change(self, value):
        self.account_mode_var.set(value)

    def _start_account_archiving(self):
        account = self.account_input_var.get().strip()
        if not account:
            messagebox.showwarning("Missing Account", "Please enter a TikTok username or account link.")
            return

        mode = self.account_mode_var.get()
        max_videos = None
        if mode == "Latest 10":
            max_videos = 10
        elif mode == "Latest 25":
            max_videos = 25
        elif mode == "Latest 50":
            max_videos = 50
        elif mode == "Latest 100":
            max_videos = 100

        self._set_busy(True)
        audio_only = self.acc_audio_var.get()
        save_meta = self.acc_meta_var.get()
        use_archive = self.acc_archive_var.get()

        def worker():
            try:
                self.event_queue.put(("status", f"Archiving account {account}..."))
                success = self.downloader.download_account(
                    account_input=account,
                    max_videos=max_videos,
                    audio_only=audio_only,
                    save_metadata=save_meta,
                    use_archive=use_archive,
                )
                self.event_queue.put(("done", (f"Account {account}", success, self.downloader.last_run_summary)))
            except Exception as e:
                self.event_queue.put(("error", str(e)))

        self.download_thread = threading.Thread(target=worker, daemon=True)
        self.download_thread.start()

    # ==================== BATCH URLS TAB ====================
    def _build_batch_tab(self):
        self.tab_batch.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(self.tab_batch, corner_radius=8)
        card.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="Paste Multiple TikTok Video URLs or @usernames (one per line):",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 4))

        self.batch_textbox = ctk.CTkTextbox(
            card,
            height=130,
            corner_radius=6,
            font=ctk.CTkFont(family="Consolas", size=11),
        )
        self.batch_textbox.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 10))

        self.batch_audio_var = ctk.BooleanVar(value=False)
        self.batch_meta_var = ctk.BooleanVar(value=False)

        ctk.CTkSwitch(
            btn_row,
            text="Audio Only (MP3)",
            variable=self.batch_audio_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="left", padx=(0, 16))

        ctk.CTkSwitch(
            btn_row,
            text="Save Info (.json)",
            variable=self.batch_meta_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="left", padx=(0, 16))

        ctk.CTkButton(
            btn_row,
            text="📂 Load from .txt file...",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._load_batch_file,
        ).pack(side="right")

        self.batch_download_btn = ctk.CTkButton(
            self.tab_batch,
            text="🚀 Download All Batch Links",
            height=46,
            corner_radius=8,
            fg_color="#8b5cf6",
            hover_color="#7c3aed",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            command=self._start_batch_download,
        )
        self.batch_download_btn.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 10))

    def _load_batch_file(self):
        file_path = filedialog.askopenfilename(
            title="Select Text File with TikTok URLs",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if file_path:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            self.batch_textbox.delete("1.0", "end")
            self.batch_textbox.insert("1.0", content)

    def _start_batch_download(self):
        lines = self.batch_textbox.get("1.0", "end").strip().splitlines()
        urls = [l.strip() for l in lines if l.strip() and not l.strip().startswith("#")]
        if not urls:
            messagebox.showwarning("No URLs", "Please paste or load at least one TikTok URL or @username.")
            return

        self._set_busy(True)
        audio_only = self.batch_audio_var.get()
        save_meta = self.batch_meta_var.get()

        def worker():
            try:
                self.event_queue.put(("status", f"Downloading batch of {len(urls)} items..."))
                results = self.downloader.download_batch(
                    urls=urls,
                    audio_only=audio_only,
                    save_metadata=save_meta,
                )
                any_ok = any(results.values())
                self.event_queue.put(("done", (f"Batch ({len(urls)} items)", any_ok, self.downloader.last_run_summary)))
            except Exception as e:
                self.event_queue.put(("error", str(e)))

        self.download_thread = threading.Thread(target=worker, daemon=True)
        self.download_thread.start()

    # ==================== SETTINGS & UPDATES TAB ====================
    def _build_settings_tab(self):
        scroll = ctk.CTkScrollableFrame(self.tab_settings, fg_color="transparent")
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure(0, weight=1)

        # Card 1: Folder
        card = ctk.CTkFrame(scroll, corner_radius=8)
        card.grid(row=0, column=0, sticky="ew", padx=6, pady=6)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="Download Location:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))

        folder_row = ctk.CTkFrame(card, fg_color="transparent")
        folder_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 10))
        folder_row.grid_columnconfigure(0, weight=1)

        self.folder_var = ctk.StringVar(value=self.output_dir)
        ctk.CTkEntry(
            folder_row,
            textvariable=self.folder_var,
            height=34,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(folder_row, text="Browse...", width=85, command=self._change_folder).grid(row=0, column=1, padx=(0, 6))
        ctk.CTkButton(
            folder_row,
            text="Open Folder",
            width=95,
            fg_color=("#3b82f6", "#2563eb"),
            command=self._open_output_folder,
        ).grid(row=0, column=2)

        # Card 2: Proxy / VPN
        card_proxy = ctk.CTkFrame(scroll, corner_radius=8)
        card_proxy.grid(row=1, column=0, sticky="ew", padx=6, pady=6)
        card_proxy.grid_columnconfigure(0, weight=1)

        proxy_title_row = ctk.CTkFrame(card_proxy, fg_color="transparent")
        proxy_title_row.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))
        proxy_title_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            proxy_title_row,
            text="🌐 Network Proxy / VPN Settings:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            proxy_title_row,
            text="⚡ Test TikTok Connection",
            width=175,
            height=28,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._test_connection,
        ).grid(row=0, column=1, sticky="e")

        proxy_input_row = ctk.CTkFrame(card_proxy, fg_color="transparent")
        proxy_input_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 4))
        proxy_input_row.grid_columnconfigure(0, weight=1)

        self.proxy_var = ctk.StringVar(value=self.downloader.proxy or "")
        self.proxy_var.trace_add("write", self._on_proxy_changed)

        ctk.CTkEntry(
            proxy_input_row,
            textvariable=self.proxy_var,
            placeholder_text="e.g. http://127.0.0.1:1080 or socks5://127.0.0.1:10808 (Leave blank if using VPN app)",
            height=34,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(proxy_input_row, text="Clear", width=60, command=lambda: self.proxy_var.set("")).grid(row=0, column=1)

        self.conn_status_label = ctk.CTkLabel(
            card_proxy,
            text="Tip: If your ISP blocks TikTok, enable Cloudflare WARP (1.1.1.1) or enter a proxy above.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=("gray50", "gray70"),
            anchor="w",
        )
        self.conn_status_label.grid(row=2, column=0, sticky="w", padx=14, pady=(0, 10))

        # Card 3: Live Updates & Appearance
        card_upd = ctk.CTkFrame(scroll, corner_radius=8)
        card_upd.grid(row=2, column=0, sticky="ew", padx=6, pady=6)
        card_upd.grid_columnconfigure(0, weight=1)

        upd_row = ctk.CTkFrame(card_upd, fg_color="transparent")
        upd_row.grid(row=0, column=0, sticky="ew", padx=14, pady=10)
        upd_row.grid_columnconfigure(0, weight=1)

        self.live_status_label = ctk.CTkLabel(
            upd_row,
            text=f"🔄 App v{APP_VERSION} ({APP_REV}) • Engine yt-dlp {ytdlp_ver.__version__}",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            anchor="w",
        )
        self.live_status_label.grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            upd_row,
            text="Check Updates Now",
            width=145,
            height=30,
            command=self._check_live_updates_async,
        ).grid(row=0, column=1, padx=(8, 8))

        theme_menu = ctk.CTkOptionMenu(
            upd_row,
            values=["Dark", "Light", "System"],
            width=95,
            command=self._change_appearance,
        )
        theme_menu.grid(row=0, column=2)
        theme_menu.set(self.settings.get("appearance") or "Dark")

        # Card 4: Bug Reporting Email
        card_bug = ctk.CTkFrame(scroll, corner_radius=8)
        card_bug.grid(row=3, column=0, sticky="ew", padx=6, pady=6)
        card_bug.grid_columnconfigure(0, weight=1)

        bug_hdr = ctk.CTkFrame(card_bug, fg_color="transparent")
        bug_hdr.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))
        bug_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            bug_hdr,
            text="🐞 Automatic Bug & Crash Email Reporting:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        self.auto_report_var = ctk.BooleanVar(value=bool(self.settings.get("auto_report_errors", True)))
        ctk.CTkSwitch(
            bug_hdr,
            text="Auto-Email on Errors",
            variable=self.auto_report_var,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            command=self._persist_settings,
        ).grid(row=0, column=1, sticky="e")

        bug_row = ctk.CTkFrame(card_bug, fg_color="transparent")
        bug_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 10))
        bug_row.grid_columnconfigure(0, weight=1)

        self.email_var = ctk.StringVar(value=self.settings.get("bug_report_email") or "")
        self.email_var.trace_add("write", lambda *_: self._persist_settings())

        ctk.CTkEntry(
            bug_row,
            textvariable=self.email_var,
            placeholder_text="Enter support email for bug alerts (or set globally in GitHub live_manifest.json)",
            height=34,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            bug_row,
            text="Send Test / Logs",
            width=125,
            command=self._manual_report_bug,
        ).grid(row=0, column=1)

    # ==================== ACTIONS & THREAD HELPERS ====================
    def _change_appearance(self, value: str):
        ctk.set_appearance_mode(value)
        self.settings["appearance"] = value
        self._persist_settings()

    def _on_proxy_changed(self, *args):
        p = self.proxy_var.get().strip() or None
        self.downloader.proxy = p
        self._persist_settings()

    def _stop_download(self):
        if not self.is_downloading:
            return
        self.stop_btn.configure(state="disabled", text="Stopping...")
        self.status_label.configure(text="⏹ Stopping download...")
        self.downloader.cancel()

    def _test_connection(self):
        self.conn_status_label.configure(text="Testing connection to TikTok...", text_color=("gray50", "gray70"))

        def worker():
            res = self.downloader.test_connection()
            self.event_queue.put(("conn_status", res))

        threading.Thread(target=worker, daemon=True).start()

    def _check_live_updates_async(self):
        self.live_status_label.configure(text=f"🔄 App Version: v{APP_VERSION} (Syncing live config from GitHub...)")

        def worker():
            cfg = fetch_live_config(proxy=self.downloader.proxy)
            self.event_queue.put(("live_config", cfg))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_live_update(self):
        dl_url = self.live_config.get("download_url")
        if not dl_url:
            webbrowser.open(f"{GITHUB_REPO_URL}/releases/latest")
            return

        self.update_action_btn.configure(state="disabled", text="Downloading Update...")

        def worker():
            def prog(pct, msg):
                self.event_queue.put(("update_progress", (pct, msg)))

            res = download_and_apply_update(dl_url, progress_cb=prog, proxy=self.downloader.proxy)
            self.event_queue.put(("update_done", res))

        threading.Thread(target=worker, daemon=True).start()

    def _get_effective_report_email(self) -> str:
        return (self.email_var.get().strip() if hasattr(self, "email_var") else "") or str(
            self.live_config.get("bug_report_email") or ""
        )

    def _manual_report_bug(self):
        email = self._get_effective_report_email()
        if not email:
            messagebox.showinfo(
                "Configure Support Email",
                "Please enter your email address in Settings -> Automatic Bug & Crash Email Reporting first.",
            )
            self.tabview.set("⚙ Settings & Updates")
            return

        self.report_bug_btn.configure(state="disabled", text="Sending...")

        def worker():
            res = send_bug_report(
                recipient_email=email,
                error_text="Manual user diagnostic & log report",
                log_lines=list(self.log_history),
                webhook_url=str(self.live_config.get("bug_report_webhook") or ""),
                proxy=self.downloader.proxy,
            )
            self.event_queue.put(("bug_report_result", (res, True)))

        threading.Thread(target=worker, daemon=True).start()

    def _auto_report_bug_if_enabled(self, error_text: str):
        if not self.auto_report_var.get():
            return
        email = self._get_effective_report_email()
        webhook = str(self.live_config.get("bug_report_webhook") or "")
        if not email and not webhook:
            return
        if error_text == self._last_auto_reported_error:
            return
        self._last_auto_reported_error = error_text

        def worker():
            res = send_bug_report(
                recipient_email=email,
                error_text=error_text,
                log_lines=list(self.log_history),
                webhook_url=webhook,
                proxy=self.downloader.proxy,
            )
            self.event_queue.put(("bug_report_result", (res, False)))

        threading.Thread(target=worker, daemon=True).start()

    def _change_folder(self):
        chosen = filedialog.askdirectory(initialdir=self.output_dir, title="Choose Download Folder")
        if chosen:
            self.output_dir = os.path.abspath(chosen)
            self.folder_var.set(self.output_dir)
            self.downloader.base_output_dir = self.output_dir
            self._persist_settings()

    def _open_output_folder(self):
        os.makedirs(self.output_dir, exist_ok=True)
        try:
            os.startfile(self.output_dir)
        except Exception as e:
            messagebox.showerror("Error", f"Could not open directory: {e}")

    # ==================== STATE & EVENT QUEUE ====================
    def _set_busy(self, busy: bool):
        self.is_downloading = busy
        state = "disabled" if busy else "normal"
        self.quick_download_btn.configure(state=state)
        self.acc_download_btn.configure(state=state)
        self.batch_download_btn.configure(state=state)
        self.stop_btn.configure(
            state="normal" if busy else "disabled",
            text="🛑 Stop Download",
        )
        if not busy:
            self.progress_bar.set(0.0)
            self.speed_label.configure(text="")

    def _log(self, text: str):
        self.log_history.append(text)
        if len(self.log_history) > 200:
            self.log_history = self.log_history[-200:]
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")

    def _process_event_queue(self):
        try:
            while True:
                event_type, data = self.event_queue.get_nowait()

                if event_type == "log":
                    msg, level = data
                    self._log(f"[{level.upper()}] {msg}")

                elif event_type == "status":
                    self.status_label.configure(text=str(data))

                elif event_type == "conn_status":
                    if data.get("success"):
                        self.conn_status_label.configure(
                            text="✔ Connection to TikTok is successful! Ready to download.",
                            text_color=("#16a34a", "#22c55e"),
                        )
                    else:
                        self.conn_status_label.configure(
                            text="✖ " + str(data.get("message", "Connection failed.")),
                            text_color=("#dc2626", "#ef4444"),
                        )

                elif event_type == "live_config":
                    self.live_config = data
                    self.downloader.apply_live_config(data)
                    if data.get("bug_report_email") and not self.email_var.get().strip():
                        self.email_var.set(data["bug_report_email"])

                    if not data.get("reachable"):
                        self.live_status_label.configure(
                            text=f"🔄 App v{APP_VERSION} ({APP_REV}) • Engine {ytdlp_ver.__version__} (Offline cache)"
                        )
                    elif data.get("update_available"):
                        new_v = data.get("latest_version")
                        self.live_status_label.configure(
                            text=f"✨ Launcher update available: v{new_v} (Current: v{APP_VERSION})"
                        )
                        self.update_banner_label.configure(
                            text=f"✨ New Launcher v{new_v} Available! {data.get('release_notes', '')[:90]}"
                        )
                        self.update_banner.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 4))
                    else:
                        self.live_status_label.configure(
                            text=f"✔ Live Synced: v{APP_VERSION} ({APP_REV}) • Engine {ytdlp_ver.__version__}"
                        )
                        ann = (data.get("announcement") or "").strip()
                        if ann:
                            self.update_banner_label.configure(text=f"ℹ {ann}")
                            self.update_action_btn.grid_remove()
                            self.update_banner.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 4))

                elif event_type == "update_progress":
                    pct, msg = data
                    self.progress_bar.set(pct)
                    self.status_label.configure(text=msg)

                elif event_type == "update_done":
                    self.update_action_btn.configure(state="normal", text="🔄 Update & Restart Now")
                    if data.get("success"):
                        self._log(f"[UPDATE] {data.get('message')}")
                        if data.get("restart_required"):
                            self.destroy()
                            return
                        messagebox.showinfo("Update Complete", data.get("message", "Updated successfully!"))
                    else:
                        messagebox.showwarning("Update Notice", data.get("message", "Could not update automatically."))

                elif event_type == "bug_report_result":
                    res, is_manual = data
                    self.report_bug_btn.configure(state="normal", text="🐞 Report Bug")
                    if res.get("success"):
                        self._log(f"[BUG REPORT] {res.get('message')}")
                        if is_manual:
                            messagebox.showinfo("Bug Report Sent", res.get("message", "Sent!"))
                    elif is_manual:
                        mailto_url = res.get("mailto_url")
                        if mailto_url and messagebox.askyesno(
                            "Open Email App?",
                            f"{res.get('message')}\n\nWould you like to open your email app with logs pre-filled?",
                        ):
                            webbrowser.open(mailto_url)
                        else:
                            messagebox.showwarning("Bug Report", res.get("message", "Failed to send report."))

                elif event_type == "progress":
                    status = data.get("status")
                    if status == "downloading":
                        pct = data.get("percentage", 0.0)
                        self.progress_bar.set(pct / 100.0)
                        speed = data.get("speed", 0) or 0
                        speed_mb = speed / (1024 * 1024)
                        dl_bytes = data.get("downloaded_bytes", 0) / (1024 * 1024)
                        tot_bytes = (data.get("total_bytes") or 0) / (1024 * 1024)

                        self.status_label.configure(text=f"Downloading: {pct:.1f}%")
                        if tot_bytes > 0:
                            self.speed_label.configure(text=f"{dl_bytes:.1f} MB / {tot_bytes:.1f} MB • {speed_mb:.2f} MB/s")
                        else:
                            self.speed_label.configure(text=f"{speed_mb:.2f} MB/s")

                    elif status == "finished":
                        self.status_label.configure(text="Finalizing and optimizing audio...")

                    elif status == "batch_item":
                        cur = data.get("current", 0)
                        tot = data.get("total", 1) or 1
                        self.progress_bar.set(cur / tot)
                        self.status_label.configure(
                            text=f"Bulk progress: {cur}/{tot} (✔ {data.get('downloaded', 0)} • ⏭ {data.get('skipped', 0)} • ✖ {data.get('failed', 0)})"
                        )

                elif event_type == "done":
                    name, success, summary = data
                    self._set_busy(False)
                    summary = summary or {}
                    if summary.get("cancelled"):
                        self.status_label.configure(text="⏹ Download stopped by user.")
                        self._log(f"[STOPPED] Cancelled {name}.")
                    elif success:
                        dl_n = summary.get("downloaded", 0)
                        sk_n = summary.get("skipped", 0)
                        fl_n = summary.get("failed", 0)
                        detail = f" ({dl_n} downloaded, {sk_n} skipped, {fl_n} failed)" if "total" in summary else ""
                        self.status_label.configure(text=f"✔ Completed {name}{detail}")
                        self._log(f"[SUCCESS] Finished {name}{detail}")
                        messagebox.showinfo("Download Complete", f"{name} completed!{detail}")
                    else:
                        self.status_label.configure(text="⚠ Finished with issues or no videos found.")
                        self._log(f"[WARNING] Finished {name} with issues or empty results.")
                        self._auto_report_bug_if_enabled(f"Download finished with failures/empty result for {name}")

                elif event_type == "error":
                    self._set_busy(False)
                    self.status_label.configure(text="✖ Error encountered.")
                    self._log(f"[ERROR] {data}")
                    self._auto_report_bug_if_enabled(str(data))
                    messagebox.showerror("Download Error", f"An error occurred:\n{data}")

        except queue.Empty:
            pass

        self.after(100, self._process_event_queue)


def launch_gui():
    """Entry point to launch the modern GUI."""
    app = ModernTikTokDownloaderGUI()
    app.mainloop()


if __name__ == "__main__":
    launch_gui()
