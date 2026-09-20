"""Live system telemetry for the HUD and for spoken status reports."""
import time

import psutil

_last_net = {"t": time.time(), "sent": 0, "recv": 0}


def _net_rates() -> tuple[float, float]:
    global _last_net
    now = time.time()
    io = psutil.net_io_counters()
    dt = max(now - _last_net["t"], 1e-3)
    up = (io.bytes_sent - _last_net["sent"]) / dt if _last_net["sent"] else 0.0
    down = (io.bytes_recv - _last_net["recv"]) / dt if _last_net["recv"] else 0.0
    _last_net = {"t": now, "sent": io.bytes_sent, "recv": io.bytes_recv}
    return max(up, 0.0), max(down, 0.0)


def get_stats() -> dict:
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    up_rate, down_rate = _net_rates()

    battery = None
    try:
        b = psutil.sensors_battery()
        if b is not None:
            battery = {"percent": round(b.percent), "plugged": bool(b.power_plugged)}
    except Exception:
        pass

    temp = None
    try:
        temps = psutil.sensors_temperatures()
        for entries in temps.values():
            if entries:
                temp = round(entries[0].current)
                break
    except Exception:
        pass

    return {
        "cpu": psutil.cpu_percent(interval=None),
        "cores": psutil.cpu_count(logical=True),
        "ram": {
            "percent": vm.percent,
            "used_gb": round(vm.used / 1e9, 1),
            "total_gb": round(vm.total / 1e9, 1),
        },
        "disk": {
            "percent": disk.percent,
            "free_gb": round(disk.free / 1e9, 1),
            "total_gb": round(disk.total / 1e9, 1),
        },
        "net": {"up_kbps": round(up_rate / 1024, 1), "down_kbps": round(down_rate / 1024, 1)},
        "battery": battery,
        "temp_c": temp,
        "uptime_s": int(time.time() - psutil.boot_time()),
        "procs": len(psutil.pids()),
    }


def spoken_status() -> str:
    s = get_stats()
    parts = [
        f"CPU is at {round(s['cpu'])} percent",
        f"memory at {round(s['ram']['percent'])} percent with "
        f"{s['ram']['used_gb']} of {s['ram']['total_gb']} gigabytes in use",
        f"disk at {round(s['disk']['percent'])} percent",
    ]
    if s["battery"]:
        state = "charging" if s["battery"]["plugged"] else "on battery"
        parts.append(f"battery at {s['battery']['percent']} percent, {state}")
    if s["temp_c"] is not None:
        parts.append(f"core temperature {s['temp_c']} degrees")
    hours = s["uptime_s"] // 3600
    mins = (s["uptime_s"] % 3600) // 60
    parts.append(f"uptime {hours} hours {mins} minutes")
    return "Status report: " + ", ".join(parts) + ". All systems nominal."
