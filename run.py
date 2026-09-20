#!/usr/bin/env python3
"""
J.A.R.V.I.S — Just A Rather Very Intelligent System
Entry point. Boots the backend server and opens the interface.

Usage:
    python run.py              # start on http://localhost:8765
    python run.py --port 9000  # custom port
    python run.py --no-browser # don't auto-open the browser
"""
import argparse
import sys
import threading
import time
import webbrowser

import uvicorn

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass  # non-reconfigurable stream (e.g. piped without a TextIOWrapper)

from config.settings import settings


def open_browser(url: str, delay: float = 1.5) -> None:
    time.sleep(delay)
    try:
        webbrowser.open(url)
    except Exception:
        pass  # headless environments


def main() -> None:
    parser = argparse.ArgumentParser(description="Boot J.A.R.V.I.S")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    url = f"http://{'localhost' if args.host == '0.0.0.0' else args.host}:{args.port}"
    print(r"""
     ██╗ █████╗ ██████╗ ██╗   ██╗██╗███████╗
     ██║██╔══██╗██╔══██╗██║   ██║██║██╔════╝
     ██║███████║██████╔╝██║   ██║██║███████╗
██   ██║██╔══██║██╔══██╗╚██╗ ██╔╝██║╚════██║
╚█████╔╝██║  ██║██║  ██║ ╚████╔╝ ██║███████║
 ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚═╝╚══════╝ 
    """)
    print(f"  Interface  →  {url}")
    print(f"  AI mode    →  {'ONLINE (Claude API)' if settings.anthropic_api_key else 'OFFLINE (local fallback)'}")
    print("  Press Ctrl+C to shut down.\n")

    if not args.no_browser:
        threading.Thread(target=open_browser, args=(url,), daemon=True).start()

    uvicorn.run("backend.server:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
