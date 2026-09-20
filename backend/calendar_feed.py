"""Read-only calendar via an .ics feed subscription (Google/Outlook/iCloud
"secret address in iCal format" URL — no OAuth needed).

Fetched synchronously on demand with a TTL cache, mirroring
backend/smarthome.py's pattern, rather than a background asyncio task
like backend/scheduler.py's: calendar reads here are purely
request-driven (no proactive "meeting starting soon" push in this
phase), so there's nothing that structurally needs to run independent
of a request the way reminder polling does.

Parsed with a minimal hand-rolled VEVENT reader — read-only usage
doesn't need a full RFC 5545 implementation, so this avoids even the
small `icalendar` dependency. Known limitation: DTSTART/DTEND values
carrying a TZID parameter are read as naive local time rather than
resolved against that timezone.
"""
import logging
import re
import time
from datetime import date, datetime

import httpx

from config.settings import settings

logger = logging.getLogger(__name__)

_CACHE_TTL = 600  # seconds
_cache: dict = {"ts": 0.0, "events": []}


class CalendarError(Exception):
    pass


def configured() -> bool:
    return bool(settings.calendar_ics_url)


def _unfold(text: str) -> str:
    """RFC 5545 line folding: a leading space/tab continues the previous line."""
    return re.sub(r"\r?\n[ \t]", "", text)


def _parse_dt(value: str) -> datetime | None:
    value = value.strip()
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def parse_events(ics_text: str) -> list[dict]:
    events = []
    for block in _unfold(ics_text).split("BEGIN:VEVENT")[1:]:
        block = block.split("END:VEVENT")[0]
        summary = start = end = None
        for line in block.splitlines():
            line = line.strip()
            if not line or ":" not in line:
                continue
            key, _, value = line.partition(":")
            key = key.split(";")[0]  # drop parameters, e.g. DTSTART;TZID=...
            if key == "SUMMARY":
                summary = value
            elif key == "DTSTART":
                start = _parse_dt(value)
            elif key == "DTEND":
                end = _parse_dt(value)
        if summary and start:
            events.append({"summary": summary, "start": start, "end": end})
    events.sort(key=lambda e: e["start"])
    return events


def get_events(force: bool = False) -> list[dict]:
    now = time.time()
    if not force and _cache["events"] and now - _cache["ts"] < _CACHE_TTL:
        return _cache["events"]
    try:
        resp = httpx.get(settings.calendar_ics_url, timeout=15.0)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        logger.exception("Calendar feed fetch failed")
        raise CalendarError(str(exc)) from exc
    events = parse_events(resp.text)
    _cache["events"] = events
    _cache["ts"] = now
    return events


def events_on(day: date) -> list[dict]:
    return [e for e in get_events() if e["start"].date() == day]
