"""Desktop automation — cross-platform (Windows / macOS / Linux), best-effort.

Everything degrades gracefully: if a capability isn't available on the host,
the function returns a human-readable explanation instead of crashing.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

from config.settings import settings

SYSTEM = platform.system()  # 'Windows' | 'Darwin' | 'Linux'

# Friendly app name → per-OS launch target
APP_MAP: dict[str, dict[str, str]] = {
    "chrome":     {"Windows": "chrome",   "Darwin": "Google Chrome", "Linux": "google-chrome"},
    "firefox":    {"Windows": "firefox",  "Darwin": "Firefox",       "Linux": "firefox"},
    "edge":       {"Windows": "msedge",   "Darwin": "Microsoft Edge","Linux": "microsoft-edge"},
    "notepad":    {"Windows": "notepad",  "Darwin": "TextEdit",      "Linux": "gedit"},
    "calculator": {"Windows": "calc",     "Darwin": "Calculator",    "Linux": "gnome-calculator"},
    "terminal":   {"Windows": "wt",       "Darwin": "Terminal",      "Linux": "gnome-terminal"},
    "vscode":     {"Windows": "code",     "Darwin": "Visual Studio Code", "Linux": "code"},
    "code":       {"Windows": "code",     "Darwin": "Visual Studio Code", "Linux": "code"},
    "spotify":    {"Windows": "spotify",  "Darwin": "Spotify",       "Linux": "spotify"},
    "explorer":   {"Windows": "explorer", "Darwin": "Finder",        "Linux": "nautilus"},
    "files":      {"Windows": "explorer", "Darwin": "Finder",        "Linux": "nautilus"},
}

SITE_MAP = {
    "youtube": "https://youtube.com", "google": "https://google.com",
    "github": "https://github.com", "gmail": "https://mail.google.com",
    "reddit": "https://reddit.com", "twitter": "https://x.com",
    "stackoverflow": "https://stackoverflow.com", "netflix": "https://netflix.com",
    "claude": "https://claude.ai", "chatgpt": "https://chat.openai.com",
}


def open_app(name: str) -> str:
    name = name.lower().strip()
    target = APP_MAP.get(name, {}).get(SYSTEM, name)
    try:
        if SYSTEM == "Windows":
            os.startfile(target)  # type: ignore[attr-defined]
        elif SYSTEM == "Darwin":
            subprocess.Popen(["open", "-a", target])
        else:
            if shutil.which(target) is None:
                return f"I couldn't find an application called {name} on this system."
            subprocess.Popen([target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Opening {name}."
    except Exception as exc:
        return f"I couldn't open {name}: {exc}"


def open_website(site_or_url: str) -> str:
    s = site_or_url.lower().strip()
    url = SITE_MAP.get(s) or (s if s.startswith("http") else f"https://{s}" if "." in s else None)
    if url is None:
        url = f"https://www.google.com/search?q={quote_plus(site_or_url)}"
    webbrowser.open(url)
    return f"Opening {site_or_url} in your browser."


def web_search(query: str) -> str:
    webbrowser.open(f"https://www.google.com/search?q={quote_plus(query)}")
    return f"Searching the web for {query}."


def play_media(query: str) -> str:
    webbrowser.open(f"https://www.youtube.com/results?search_query={quote_plus(query)}")
    return f"Pulling up {query} on YouTube."


def open_path(path_str: str) -> str:
    p = Path(path_str).expanduser()
    if not p.exists():
        return f"That path doesn't exist: {p}"
    try:
        if SYSTEM == "Windows":
            os.startfile(p)  # type: ignore[attr-defined]
        elif SYSTEM == "Darwin":
            subprocess.Popen(["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p)])
        return f"Opening {p.name}."
    except Exception as exc:
        return f"Couldn't open that: {exc}"


def take_screenshot() -> str:
    out = settings.root / "memory" / f"screenshot_{datetime.now():%Y%m%d_%H%M%S}.png"
    try:
        if SYSTEM == "Windows":
            import importlib
            ig = importlib.import_module("PIL.ImageGrab")
            ig.grab().save(out)
        elif SYSTEM == "Darwin":
            subprocess.run(["screencapture", "-x", str(out)], check=True)
        else:
            for cmd in (["gnome-screenshot", "-f", str(out)],
                        ["scrot", str(out)],
                        ["import", "-window", "root", str(out)]):
                if shutil.which(cmd[0]):
                    subprocess.run(cmd, check=True)
                    break
            else:
                return "No screenshot tool found. Install gnome-screenshot or scrot."
        return f"Screenshot saved to {out}."
    except Exception as exc:
        return f"Screenshot failed: {exc}"


def set_volume(direction_or_level: str) -> str:
    try:
        if SYSTEM == "Linux" and shutil.which("amixer"):
            arg = {"up": "5%+", "down": "5%-", "mute": "toggle"}.get(direction_or_level)
            if arg is None and direction_or_level.isdigit():
                arg = f"{direction_or_level}%"
            if arg:
                subprocess.run(["amixer", "-q", "sset", "Master", arg], check=True)
                return f"Volume {direction_or_level}."
        elif SYSTEM == "Darwin":
            if direction_or_level.isdigit():
                subprocess.run(["osascript", "-e", f"set volume output volume {direction_or_level}"], check=True)
                return f"Volume set to {direction_or_level} percent."
            delta = {"up": "+10", "down": "-10"}.get(direction_or_level)
            if delta:
                subprocess.run(["osascript", "-e",
                                f"set volume output volume (output volume of (get volume settings) {delta})"],
                               check=True)
                return f"Volume {direction_or_level}."
            if direction_or_level == "mute":
                subprocess.run(["osascript", "-e", "set volume output muted true"], check=True)
                return "Muted."
        elif SYSTEM == "Windows":
            # pycaw if installed, else nircmd if present
            try:
                from ctypes import POINTER, cast
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
                dev = AudioUtilities.GetSpeakers()
                iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                vol = cast(iface, POINTER(IAudioEndpointVolume))
                cur = vol.GetMasterVolumeLevelScalar()
                if direction_or_level == "up":
                    vol.SetMasterVolumeLevelScalar(min(1.0, cur + 0.1), None)
                elif direction_or_level == "down":
                    vol.SetMasterVolumeLevelScalar(max(0.0, cur - 0.1), None)
                elif direction_or_level == "mute":
                    vol.SetMute(not vol.GetMute(), None)
                elif direction_or_level.isdigit():
                    vol.SetMasterVolumeLevelScalar(int(direction_or_level) / 100, None)
                return f"Volume {direction_or_level}."
            except ImportError:
                return "Install pycaw for volume control on Windows: pip install pycaw comtypes"
        return "Volume control isn't available on this system."
    except Exception as exc:
        return f"Volume control failed: {exc}"


def read_clipboard() -> str:
    try:
        if SYSTEM == "Windows":
            out = subprocess.check_output(["powershell", "-command", "Get-Clipboard"], timeout=3)
            text = out.decode(errors="ignore").strip()
        elif SYSTEM == "Darwin":
            text = subprocess.check_output(["pbpaste"], timeout=3).decode(errors="ignore").strip()
        else:
            tool = "xclip" if shutil.which("xclip") else "xsel" if shutil.which("xsel") else None
            if not tool:
                return "Install xclip to read the clipboard on Linux."
            args = ["xclip", "-selection", "clipboard", "-o"] if tool == "xclip" else ["xsel", "-b"]
            text = subprocess.check_output(args, timeout=3).decode(errors="ignore").strip()
        if not text:
            return "The clipboard is empty."
        return f"Clipboard contains: {text[:400]}"
    except Exception as exc:
        return f"Couldn't read the clipboard: {exc}"


def power(action: str) -> str:
    if not settings.allow_power_commands:
        return ("Power commands are disabled for safety. "
                "Set JARVIS_ALLOW_POWER=true in .env to enable shutdown, restart and sleep.")
    cmds = {
        "Windows": {"shutdown": "shutdown /s /t 5", "restart": "shutdown /r /t 5",
                    "sleep": "rundll32.exe powrprof.dll,SetSuspendState 0,1,0"},
        "Darwin": {"shutdown": "sudo shutdown -h now", "restart": "sudo shutdown -r now",
                   "sleep": "pmset sleepnow"},
        "Linux": {"shutdown": "systemctl poweroff", "restart": "systemctl reboot",
                  "sleep": "systemctl suspend"},
    }
    cmd = cmds.get(SYSTEM, {}).get(action)
    if not cmd:
        return f"I can't {action} this system."
    subprocess.Popen(cmd, shell=True)
    return f"Initiating {action}. Goodbye for now."
