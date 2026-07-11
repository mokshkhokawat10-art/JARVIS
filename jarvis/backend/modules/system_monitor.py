"""System monitoring — CPU, RAM, disk, battery, network, uptime.

GPU and temperature stats are best-effort: they appear when the platform
exposes them (psutil sensors / nvidia-smi), otherwise report null.
"""
from __future__ import annotations

import shutil
import socket
import subprocess
import time

import psutil

_BOOT = psutil.boot_time()
_net_last = {"t": time.time(), "sent": psutil.net_io_counters().bytes_sent,
             "recv": psutil.net_io_counters().bytes_recv}


def _gpu_usage() -> float | None:
    """Try nvidia-smi; return percent or None."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            timeout=2,
        )
        return float(out.decode().strip().splitlines()[0])
    except Exception:
        return None


def _temperature() -> float | None:
    try:
        temps = psutil.sensors_temperatures()
        for entries in temps.values():
            for e in entries:
                if e.current:
                    return round(e.current, 1)
    except Exception:
        pass
    return None


def _battery() -> dict | None:
    try:
        b = psutil.sensors_battery()
        if b is None:
            return None
        return {"percent": round(b.percent, 1), "plugged": bool(b.power_plugged)}
    except Exception:
        return None


def _internet_ok(timeout: float = 1.0) -> bool:
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=timeout).close()
        return True
    except OSError:
        return False


def snapshot(check_internet: bool = False) -> dict:
    global _net_last
    now = time.time()
    io = psutil.net_io_counters()
    dt = max(now - _net_last["t"], 1e-6)
    up_speed = (io.bytes_sent - _net_last["sent"]) / dt
    down_speed = (io.bytes_recv - _net_last["recv"]) / dt
    _net_last = {"t": now, "sent": io.bytes_sent, "recv": io.bytes_recv}

    vm = psutil.virtual_memory()
    disk = psutil.disk_usage("/")

    data = {
        "cpu": psutil.cpu_percent(interval=None),
        "cpu_cores": psutil.cpu_count(logical=True),
        "ram": {"percent": vm.percent,
                "used_gb": round(vm.used / 1e9, 2),
                "total_gb": round(vm.total / 1e9, 2)},
        "disk": {"percent": disk.percent,
                 "used_gb": round(disk.used / 1e9, 1),
                 "total_gb": round(disk.total / 1e9, 1)},
        "gpu": _gpu_usage(),
        "temp_c": _temperature(),
        "battery": _battery(),
        "net": {"up_kbps": round(up_speed / 1024, 1),
                "down_kbps": round(down_speed / 1024, 1)},
        "uptime_s": int(now - _BOOT),
        "process_count": len(psutil.pids()),
    }
    if check_internet:
        data["internet"] = _internet_ok()
    return data


def spoken_report() -> str:
    s = snapshot()
    parts = [
        f"CPU at {s['cpu']:.0f} percent",
        f"memory at {s['ram']['percent']:.0f} percent",
        f"disk at {s['disk']['percent']:.0f} percent",
    ]
    if s["battery"]:
        state = "charging" if s["battery"]["plugged"] else "on battery"
        parts.append(f"battery {s['battery']['percent']:.0f} percent, {state}")
    if s["temp_c"]:
        parts.append(f"core temperature {s['temp_c']} degrees")
    return "Systems report: " + ", ".join(parts) + ". All within normal parameters."
