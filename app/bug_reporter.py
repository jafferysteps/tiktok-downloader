"""
Automatic and 1-click bug & diagnostic report sender.
Supports email dispatch via FormSubmit HTTPS endpoint or custom webhook, plus mailto fallback.
"""

import getpass
import json
import os
import platform
import sys
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.config import APP_NAME, APP_VERSION, GITHUB_REPO_URL


def collect_diagnostics(
    error_text: str,
    log_lines: Optional[List[str]] = None,
    user_note: str = "",
) -> str:
    """Builds a clean diagnostic summary without leaking sensitive local paths/secrets."""
    recent_logs = "\n".join((log_lines or [])[-60:])
    lines = [
        f"App: {APP_NAME} v{APP_VERSION}",
        f"Timestamp (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"OS: {platform.platform()}",
        f"Python/Runtime: {'Frozen EXE' if getattr(sys, 'frozen', False) else sys.version.split()[0]}",
        f"PC User: {getpass.getuser()}@{platform.node()}",
    ]
    if user_note.strip():
        lines.extend(["", "--- User Note ---", user_note.strip()])
    lines.extend([
        "",
        "--- Error Summary ---",
        error_text.strip() or "(No exception text)",
        "",
        "--- Recent Activity Logs ---",
        recent_logs or "(No logs captured)",
    ])
    return "\n".join(lines)


def build_mailto_url(recipient_email: str, subject: str, body: str) -> str:
    """Builds a mailto: URL truncated safely for Windows shell length limits."""
    safe_body = body[:1400]
    params = urllib.parse.urlencode({"subject": subject, "body": safe_body}, quote_via=urllib.parse.quote)
    return f"mailto:{recipient_email}?{params}"


def send_bug_report(
    recipient_email: str,
    error_text: str,
    log_lines: Optional[List[str]] = None,
    webhook_url: str = "",
    proxy: Optional[str] = None,
    user_note: str = "",
) -> Dict[str, Any]:
    """
    Sends a bug report over HTTPS to either a configured webhook URL or FormSubmit email relay.
    Returns dict with 'success', 'message', and optional 'mailto_url'.
    """
    subject = f"[{APP_NAME} v{APP_VERSION}] Issue Report on {platform.node()}"
    diagnostics = collect_diagnostics(error_text=error_text, log_lines=log_lines, user_note=user_note)
    mailto_url = build_mailto_url(recipient_email, subject, diagnostics) if recipient_email else ""

    proxies = {"http": proxy, "https": proxy} if proxy else None

    # 1. Try custom webhook if provided in live_manifest.json
    if webhook_url:
        try:
            from curl_cffi import requests

            payload = {
                "app": APP_NAME,
                "version": APP_VERSION,
                "subject": subject,
                "recipient_email": recipient_email,
                "error": error_text,
                "note": user_note,
                "diagnostics": diagnostics,
            }
            resp = requests.post(webhook_url, json=payload, proxies=proxies, timeout=10)
            if 200 <= resp.status_code < 300:
                return {
                    "success": True,
                    "message": "Bug report sent automatically via configured webhook.",
                    "mailto_url": mailto_url,
                }
        except Exception:
            pass

    # 2. Try FormSubmit.co HTTPS AJAX email relay if recipient_email is configured
    if recipient_email:
        try:
            from curl_cffi import requests

            endpoint = f"https://formsubmit.co/ajax/{urllib.parse.quote(recipient_email)}"
            payload = {
                "_subject": subject,
                "_template": "box",
                "app_version": APP_VERSION,
                "device": platform.node(),
                "error": error_text[:500],
                "diagnostics": diagnostics,
            }
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Origin": GITHUB_REPO_URL,
                "Referer": GITHUB_REPO_URL,
            }
            resp = requests.post(endpoint, json=payload, headers=headers, proxies=proxies, timeout=12)
            if resp.status_code == 200:
                data = {}
                try:
                    data = resp.json()
                except Exception:
                    pass
                msg = str(data.get("message", ""))
                if data.get("success") in (True, "true") or "activate" in msg.lower():
                    note = (
                        "Bug report submitted! (First-time setup: check your inbox to click FormSubmit's activation link.)"
                        if "activate" in msg.lower()
                        else f"Bug report emailed to {recipient_email}."
                    )
                    return {"success": True, "message": note, "mailto_url": mailto_url}
        except Exception as e:
            return {
                "success": False,
                "message": f"Auto-email failed ({e}). You can send via your mail app or GitHub Issues.",
                "mailto_url": mailto_url,
            }

    return {
        "success": False,
        "message": "No report email configured yet. Set a report email in Settings or live_manifest.json.",
        "mailto_url": mailto_url,
    }
