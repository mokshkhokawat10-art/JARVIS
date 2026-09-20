"""Desktop automation: apps, websites, search, media, volume, screenshots, power.

Everything is best-effort and cross-platform where practical; failures return a
polite spoken explanation instead of raising.
"""
import logging
import subprocess
import time
import urllib.parse
import webbrowser
from pathlib import Path

from config.settings import settings

logger = logging.getLogger(__name__)

# ── websites ─────────────────────────────────────────────
SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "reddit": "https://www.reddit.com",
    "twitter": "https://twitter.com",
    "x": "https://twitter.com",
    "instagram": "https://www.instagram.com",
    "whatsapp": "https://web.whatsapp.com",
    "netflix": "https://www.netflix.com",
    "spotify": "https://open.spotify.com",
    "maps": "https://maps.google.com",
    "translate": "https://translate.google.com",
    "wikipedia": "https://www.wikipedia.org",
    "stack overflow": "https://stackoverflow.com",
    "stackoverflow": "https://stackoverflow.com",
    "amazon": "https://www.amazon.com",
    "claude": "https://claude.ai",
    "chatgpt": "https://chatgpt.com",
    "drive": "https://drive.google.com",
    "calendar": "https://calendar.google.com",
}

# ── native apps per platform ─────────────────────────────
WIN_APPS = {
    "chrome": "chrome", "edge": "msedge", "firefox": "firefox",
    "notepad": "notepad", "calculator": "calc", "calc": "calc",
    "code": "code", "vs code": "code", "vscode": "code",
    "explorer": "explorer", "files": "explorer", "file explorer": "explorer",
    "terminal": "wt", "cmd": "cmd", "command prompt": "cmd", "powershell": "powershell",
    "paint": "mspaint", "word": "winword", "excel": "excel", "powerpoint": "powernt".replace("nt", "point"),
    "spotify": "spotify", "task manager": "taskmgr", "settings": "ms-settings:",
    "control panel": "control", "snipping tool": "snippingtool",
}
MAC_APPS = {
    "chrome": "Google Chrome", "safari": "Safari", "firefox": "Firefox",
    "notes": "Notes", "calculator": "Calculator", "code": "Visual Studio Code",
    "vs code": "Visual Studio Code", "terminal": "Terminal", "finder": "Finder",
    "spotify": "Spotify", "music": "Music", "settings": "System Settings",
}
LINUX_APPS = {
    "chrome": "google-chrome", "chromium": "chromium", "firefox": "firefox",
    "code": "code", "vs code": "code", "terminal": "x-terminal-emulator",
    "files": "nautilus", "calculator": "gnome-calculator",
}


def open_app(name: str) -> str:
    name = name.strip().lower()
    u = settings.user
    try:
        if settings.platform == "Windows":
            target = WIN_APPS.get(name, name)
            subprocess.Popen(f'start "" "{target}"', shell=True)
        elif settings.platform == "Darwin":
            target = MAC_APPS.get(name, name.title())
            subprocess.Popen(["open", "-a", target])
        else:
            target = LINUX_APPS.get(name, name)
            subprocess.Popen([target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Opening {name}, {u}."
    except Exception:
        logger.exception("Failed to open app %r", name)
        return f"I couldn't launch {name}, {u}. It may not be installed under that name."


def open_site(name: str) -> str:
    key = name.strip().lower().removeprefix("the ").strip()
    url = SITES.get(key)
    if url is None:
        if "." in key and " " not in key:
            url = key if key.startswith("http") else f"https://{key}"
        else:
            return web_search(name)
    webbrowser.open(url)
    return f"Opening {key} in your browser."


def open_anything(name: str) -> str:
    """`open X` — prefer a known site, else try a native app."""
    key = name.strip().lower()
    if key in SITES or ("." in key and " " not in key):
        return open_site(key)
    return open_app(key)


def web_search(query: str) -> str:
    q = urllib.parse.quote_plus(query.strip())
    webbrowser.open(f"https://www.google.com/search?q={q}")
    return f"Searching the web for {query.strip()}."


def play_media(query: str) -> str:
    q = urllib.parse.quote_plus(query.strip())
    webbrowser.open(f"https://www.youtube.com/results?search_query={q}")
    return f"Pulling up {query.strip()} on YouTube."


# ── volume ───────────────────────────────────────────────
def set_volume(percent: int) -> str:
    percent = max(0, min(100, percent))
    u = settings.user
    try:
        if settings.platform == "Windows":
            try:
                from comtypes import CLSCTX_ALL  # type: ignore
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # type: ignore
                dev = AudioUtilities.GetSpeakers()
                iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                vol = iface.QueryInterface(IAudioEndpointVolume)
                vol.SetMasterVolumeLevelScalar(percent / 100.0, None)
                return f"Volume set to {percent} percent."
            except ImportError:
                return ("Precise volume control on Windows needs two small packages. "
                        "Run: pip install pycaw comtypes — then ask me again.")
        elif settings.platform == "Darwin":
            subprocess.run(["osascript", "-e", f"set volume output volume {percent}"], check=True)
            return f"Volume set to {percent} percent."
        else:
            subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{percent}%"], check=True)
            return f"Volume set to {percent} percent."
    except Exception:
        logger.exception("Failed to set volume to %s%%", percent)
        return f"I couldn't adjust the volume on this system, {u}."


def nudge_volume(direction: str) -> str:
    try:
        if settings.platform == "Windows":
            import ctypes
            key = {"up": 0xAF, "down": 0xAE, "mute": 0xAD}[direction]
            for _ in range(1 if direction == "mute" else 4):
                ctypes.windll.user32.keybd_event(key, 0, 0, 0)
                ctypes.windll.user32.keybd_event(key, 0, 2, 0)
            return {"up": "Volume up.", "down": "Volume down.", "mute": "Muted."}[direction]
        if settings.platform == "Darwin":
            delta = {"up": "+ 8", "down": "- 8"}.get(direction)
            if direction == "mute":
                subprocess.run(["osascript", "-e", "set volume with output muted"], check=True)
                return "Muted."
            subprocess.run(
                ["osascript", "-e", f"set volume output volume ((output volume of (get volume settings)) {delta})"],
                check=True)
            return f"Volume {direction}."
        # Linux
        if direction == "mute":
            subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"], check=True)
            return "Toggled mute."
        sign = "+" if direction == "up" else "-"
        subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{sign}8%"], check=True)
        return f"Volume {direction}."
    except Exception:
        logger.exception("Failed to nudge volume (%s)", direction)
        return "Volume control isn't available on this system."


# ── screenshots ─────────────────────────────────────────
def screenshot() -> str:
    try:
        from PIL import ImageGrab  # type: ignore
    except ImportError:
        return ("Screenshots need the Pillow package. "
                "Run: pip install Pillow — then ask me again.")
    try:
        img = ImageGrab.grab()
        path = settings.memory_dir / f"screenshot_{int(time.time())}.png"
        img.save(path)
        return f"Screenshot captured and saved to the memory folder as {path.name}."
    except Exception:
        logger.exception("Screenshot capture failed")
        return "I couldn't capture the screen on this system."


# ── power (gated by JARVIS_ALLOW_POWER) ─────────────────
def power(action: str) -> str:
    if not settings.allow_power:
        return ("Power commands are locked, as a safety measure. "
                "Set JARVIS underscore ALLOW underscore POWER to true in the dot env file to enable them.")
    cmds = {
        "Windows": {
            "shutdown": "shutdown /s /t 5", "restart": "shutdown /r /t 5",
            "sleep": "rundll32.exe powrprof.dll,SetSuspendState 0,1,0", "lock": "rundll32.exe user32.dll,LockWorkStation",
        },
        "Darwin": {
            "shutdown": "osascript -e 'tell app \"System Events\" to shut down'",
            "restart": "osascript -e 'tell app \"System Events\" to restart'",
            "sleep": "pmset sleepnow", "lock": "pmset displaysleepnow",
        },
        "Linux": {
            "shutdown": "systemctl poweroff", "restart": "systemctl reboot",
            "sleep": "systemctl suspend", "lock": "loginctl lock-session",
        },
    }
    cmd = cmds.get(settings.platform, {}).get(action)
    if not cmd:
        return f"I can't {action} this system."
    try:
        subprocess.Popen(cmd, shell=True)
        return f"Executing {action}. Goodbye for now, {settings.user}."
    except Exception:
        logger.exception("Power action %r failed", action)
        return f"The {action} command failed."
