"""Calendar plugin — read-only, via an .ics feed subscription.

"what's on my calendar [today/tomorrow]", "do I have any meetings
[today/tomorrow]", "am I free at <time>". Event creation/editing needs
full OAuth and is explicitly out of scope here.
"""
import re
from datetime import datetime, timedelta

from backend import calendar_feed

NAME = "calendar"
PATTERNS = [
    r"^what'?s on my calendar(?: (today|tomorrow))?\??$",
    r"^(?:do i have|what) (?:any )?(?:meetings|events)(?: (today|tomorrow))?\??$",
    r"^am i free at (.+)\??$",
]

_TIME_RE = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", re.I)


def _not_configured():
    return "Calendar isn't connected yet — set CALENDAR_ICS_URL in the dot env file."


def _format_event(e):
    start = e["start"]
    when = "all day" if start.hour == 0 and start.minute == 0 and e["end"] is None else \
        start.strftime("%I:%M %p").lstrip("0")
    return f"{e['summary']} ({when})"


def _events_for(day_offset):
    day = (datetime.now() + timedelta(days=day_offset)).date()
    try:
        return calendar_feed.events_on(day), None
    except calendar_feed.CalendarError as exc:
        return None, f"I couldn't reach your calendar: {exc}"


def _list_events(day_offset, label):
    events, err = _events_for(day_offset)
    if err:
        return err
    if not events:
        return f"Nothing on your calendar {label}."
    return f"{label.capitalize()} you have: " + "; ".join(_format_event(e) for e in events) + "."


def _am_i_free(time_text):
    m = _TIME_RE.search(time_text)
    if not m:
        return 'Try "am I free at 3pm?"'
    hour = int(m.group(1)) % 12
    if m.group(3).lower() == "pm":
        hour += 12
    minute = int(m.group(2) or 0)

    events, err = _events_for(0)
    if err:
        return err
    target = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
    for e in events:
        end = e["end"] or (e["start"] + timedelta(hours=1))
        if e["start"] <= target < end:
            return f"No — you have {e['summary']} at that time."
    return "Yes, you're free then."


def handle(match, text):
    if not calendar_feed.configured():
        return _not_configured()

    low = text.lower().strip()

    m = re.match(r"^what'?s on my calendar(?: (today|tomorrow))?\??$", low)
    if m:
        day = m.group(1) or "today"
        return _list_events(1 if day == "tomorrow" else 0, day)

    m = re.match(r"^(?:do i have|what) (?:any )?(?:meetings|events)(?: (today|tomorrow))?\??$", low)
    if m:
        day = m.group(1) or "today"
        return _list_events(1 if day == "tomorrow" else 0, day)

    m = re.match(r"^am i free at (.+)\??$", low)
    if m:
        return _am_i_free(m.group(1))

    return None
