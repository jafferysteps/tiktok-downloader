#!/usr/bin/env python3
"""
TikTok Downloader - Unified Entry Point

- Double-click or run without arguments to launch the Modern GUI:
    python main.py

- Run with CLI flags for automated or terminal downloads:
    python main.py -v <video_url>
    python main.py -a @username -n 10
    python main.py -i (interactive terminal menu)
"""

import sys
import os

# Ensure the app package is on the python search path
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

def entry():
    # If launched without arguments, default to the user-friendly Modern GUI
    if len(sys.argv) == 1 or "--gui" in sys.argv or "-g" in sys.argv:
        from app.gui import launch_gui
        launch_gui()
    else:
        from app.cli import main
        main()

if __name__ == "__main__":
    entry()
