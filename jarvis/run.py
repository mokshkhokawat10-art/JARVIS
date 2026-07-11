#!/usr/bin/env python3
"""
J.A.R.V.I.S — Just A Rather Very Intelligent System
Entry point. Boots the backend server and opens the interface.

Usage:
    python run.py                # start on http://localhost:8765
    python run.py --port 9000    # custom port
    python run.py --dev          # auto-reload on code changes (development)
    python run.py --no-browser   # don't auto-open the browser
    python run.py --doctor       # check your environment and exit
"""
import argparse
import shutil
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GREEN, YELLOW, RED, DIM, RESET = "\033[92m", "\033[93m", "\033[91m", "\033[2m", "\033[0m"


def _tick(ok: bool) -> str:
    return f"{GREEN}OK{RESET}" if ok else f"{YELLOW}!!{RESET}"


def preflight(verbose: bool = True) -> bool:
    """Check the environment before booting. Returns False on a hard blocker."""
    lines, hard_ok = [], True

    # Python version (hard requirement)
    py_ok = sys.version_info >= (3, 10)
    hard_ok &= py_ok
    lines.append((py_ok, f"Python {sys.version_info.major}.{sys.version_info.minor}",
                  "" if py_ok else "needs 3.10+"))

    # Core deps (hard requirement)
    missing = [m for m in ("fastapi", "uvicorn", "httpx", "dotenv", "psutil")
               if not _has(m)]
    deps_ok = not missing
    hard_ok &= deps_ok
    lines.append((deps_ok, "Core dependencies",
                  "" if deps_ok else f"missing {', '.join(missing)} — run: pip install -r requirements.txt"))

    # .env (soft — offline mode still works)
    env_ok = (ROOT / ".env").exists()
    lines.append((env_ok, ".env file",
                  "" if env_ok else "not found — copy .env.example to .env (offline mode meanwhile)"))

    # API key (soft — informational)
    from config.settings import settings  # safe: dotenv import already checked
    key_ok = settings.online
    lines.append((key_ok, "Anthropic API key",
                  "ONLINE — full intelligence" if key_ok else "empty — running OFFLINE fallback"))

    # Optional niceties (soft)
    lines.append((_has("PIL"), "Pillow (screenshots)", "" if _has("PIL") else "optional"))

    if verbose:
        print(f"\n  {DIM}PRE-FLIGHT CHECK{RESET}")
        for ok, label, note in lines:
            note = f"  {DIM}{note}{RESET}" if note else ""
            print(f"   [{_tick(ok)}] {label}{note}")
        print()

    if not hard_ok:
        print(f"  {RED}Cannot start — resolve the items above.{RESET}\n")
    return hard_ok


def _has(mod: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(mod) is not None


def open_browser(url: str, delay: float = 1.5) -> None:
    time.sleep(delay)
    try:
        webbrowser.open(url)
    except Exception:
        pass  # headless environments


BANNER = r"""
     ██╗ █████╗ ██████╗ ██╗   ██╗██╗███████╗
     ██║██╔══██╗██╔══██╗██║   ██║██║██╔════╝
     ██║███████║██████╔╝██║   ██║██║███████╗
██   ██║██╔══██║██╔══██╗╚██╗ ██╔╝██║╚════██║
╚█████╔╝██║  ██║██║  ██║ ╚████╔╝ ██║███████║
 ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚═╝╚══════╝
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Boot J.A.R.V.I.S")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--dev", action="store_true", help="auto-reload on code changes")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--doctor", action="store_true", help="check environment and exit")
    args = parser.parse_args()

    if args.doctor:
        sys.exit(0 if preflight() else 1)

    if not preflight():
        sys.exit(1)

    import uvicorn
    from config.settings import settings

    host = args.host or settings.host
    port = args.port or settings.port
    url = f"http://{'localhost' if host == '0.0.0.0' else host}:{port}"

    print(BANNER)
    print(f"  Interface  →  {url}")
    print(f"  AI mode    →  {'ONLINE (Claude API)' if settings.online else 'OFFLINE (local fallback)'}")
    print(f"  Mode       →  {'DEV (auto-reload)' if args.dev else 'production'}")
    print("  Press Ctrl+C to shut down.\n")

    if not args.no_browser and not args.dev:
        threading.Thread(target=open_browser, args=(url,), daemon=True).start()

    uvicorn.run(
        "backend.server:app",
        host=host,
        port=port,
        log_level="info" if args.dev else "warning",
        reload=args.dev,
        reload_dirs=[str(ROOT / "backend"), str(ROOT / "plugins"), str(ROOT / "config")] if args.dev else None,
    )


if __name__ == "__main__":
    main()
