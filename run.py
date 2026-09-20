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
from backend.logging_config import configure as configure_logging


def open_browser(url: str, delay: float = 1.5) -> None:
    time.sleep(delay)
    try:
        webbrowser.open(url)
    except Exception:
        pass  # headless environments


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description="Boot J.A.R.V.I.S")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    tls_ready = settings.tls_enabled and settings.cert_path.exists() and settings.key_path.exists()
    scheme = "https" if tls_ready else "http"
    local_host = "localhost" if args.host == "0.0.0.0" else args.host
    local_url = f"{scheme}://{local_host}:{args.port}/?token={settings.auth_token}"
    lan_url = f"{scheme}://{settings.lan_ip}:{args.port}/?token={settings.auth_token}"

    print(r"""
     ██╗ █████╗ ██████╗ ██╗   ██╗██╗███████╗
     ██║██╔══██╗██╔══██╗██║   ██║██║██╔════╝
     ██║███████║██████╔╝██║   ██║██║███████╗
██   ██║██╔══██║██╔══██╗╚██╗ ██╔╝██║╚════██║
╚█████╔╝██║  ██║██║  ██║ ╚████╔╝ ██║███████║
 ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚═╝╚══════╝
    """)
    print(f"  Interface   →  {local_url}")
    if args.host == "0.0.0.0":
        print(f"  On your LAN →  {lan_url}   (e.g. from your phone)")
    print(f"  AI mode     →  {'ONLINE (Claude API)' if settings.anthropic_api_key else 'OFFLINE (local fallback)'}")
    if not tls_ready and settings.tls_enabled:
        print("  [warn] TLS certificate unavailable — running over plain HTTP;")
        print("         voice input will only work from this machine (localhost).")
    elif tls_ready:
        print("  Each new device will show a one-time \"not secure\" warning for the")
        print("  self-signed certificate — click through it, then it works normally.")
    print("  Press Ctrl+C to shut down.\n")

    if not args.no_browser:
        threading.Thread(target=open_browser, args=(local_url,), daemon=True).start()

    ssl_kwargs = {}
    if tls_ready:
        ssl_kwargs = {"ssl_certfile": str(settings.cert_path), "ssl_keyfile": str(settings.key_path)}
    uvicorn.run("backend.server:app", host=args.host, port=args.port, log_level="warning", **ssl_kwargs)


if __name__ == "__main__":
    main()
