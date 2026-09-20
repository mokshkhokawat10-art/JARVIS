"""Reminders plugin — "remind me to X [in/at/on Y]", list, and cancel.

Fires independently of any request: backend/scheduler.py polls
memory.due_reminders() and pushes a "notify" message when one comes due,
whether or not anyone's currently asking JARVIS anything.
"""
import re
from datetime import datetime, timedelta

from backend.memory import memory

NAME = "reminders"
PATTERNS = [
    r"^remind me to (.+)$",
    r"^set (?:a |an )?reminder (?:to |that )?(.+)$",
    r"^what are my reminders\??$",
    r"^(?:list|show) (?:my )?reminders\??$",
    r"^cancel (?:the |my )?reminder (?:about |for |to )?(.+)$",
]

_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_DEFAULT_HOUR = 9  # "on monday" with no time given -> 9am that day

_TIME_RE = re.compile(
    r"\b(?:"
    r"in (?P<n>\d+)\s*(?P<unit>minute|min|hour|hr|day)s?"
    r"|(?:at\s+)?(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>am|pm)"
    r"|(?P<tomorrow>tomorrow)(?:\s+at\s+(?P<t_hour>\d{1,2})(?::(?P<t_minute>\d{2}))?\s*(?P<t_ampm>am|pm)?)?"
    r"|on\s+(?P<weekday>monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
    r"(?:\s+at\s+(?P<w_hour>\d{1,2})(?::(?P<w_minute>\d{2}))?\s*(?P<w_ampm>am|pm)?)?"
    r")\b",
    re.I,
)


def _parse_when(text, now=None):
    """Finds a trailing time expression in `text`; returns (due_datetime,
    text_with_the_expression_removed). due_datetime is None if nothing
    recognizable was found."""
    now = now or datetime.now()
    m = _TIME_RE.search(text)
    if not m:
        return None, text.strip()

    remaining = re.sub(r"\s+", " ", text[: m.start()] + text[m.end():]).strip(" ,.")

    if m.group("n"):
        unit = {"minute": "minutes", "min": "minutes", "hour": "hours", "hr": "hours", "day": "days"}[m.group("unit")]
        return now + timedelta(**{unit: int(m.group("n"))}), remaining

    if m.group("hour") and m.group("ampm"):
        hour = int(m.group("hour")) % 12
        if m.group("ampm").lower() == "pm":
            hour += 12
        due = now.replace(hour=hour, minute=int(m.group("minute") or 0), second=0, microsecond=0)
        if due <= now:
            due += timedelta(days=1)
        return due, remaining

    if m.group("tomorrow"):
        hour, minute = _DEFAULT_HOUR, 0
        if m.group("t_hour"):
            hour = int(m.group("t_hour")) % 12
            if (m.group("t_ampm") or "am").lower() == "pm":
                hour += 12
            minute = int(m.group("t_minute") or 0)
        due = (now + timedelta(days=1)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        return due, remaining

    if m.group("weekday"):
        target = _WEEKDAYS.index(m.group("weekday").lower())
        days_ahead = (target - now.weekday()) % 7 or 7  # today's name means next week's
        hour, minute = _DEFAULT_HOUR, 0
        if m.group("w_hour"):
            hour = int(m.group("w_hour")) % 12
            if (m.group("w_ampm") or "am").lower() == "pm":
                hour += 12
            minute = int(m.group("w_minute") or 0)
        due = (now + timedelta(days=days_ahead)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        return due, remaining

    return None, text.strip()


def _add_reminder(body):
    recurring = None
    if re.search(r"\bevery day\b|\bdaily\b", body, re.I):
        recurring = "daily"
        body = re.sub(r"\bevery day\b|\bdaily\b", "", body, flags=re.I)
    elif re.search(r"\bevery week\b|\bweekly\b", body, re.I):
        recurring = "weekly"
        body = re.sub(r"\bevery week\b|\bweekly\b", "", body, flags=re.I)

    due, task = _parse_when(body)
    task = re.sub(r"\s+", " ", task).strip(" ,.") or body.strip()
    if due is None:
        return ('When should I remind you? Try "remind me to call mom at 5pm" '
                'or "in 20 minutes".')

    memory.add_reminder(task, due.timestamp(), recurring)
    when_str = due.strftime("%A at %I:%M %p").replace(" 0", " ")
    recur_note = {"daily": " every day", "weekly": " every week"}.get(recurring, "")
    return f"Got it — I'll remind you to {task} on {when_str}{recur_note}."


def _list_reminders():
    items = memory.upcoming_reminders(limit=8)
    if not items:
        return "You have no upcoming reminders."
    parts = []
    for r in items:
        when = datetime.fromtimestamp(r["due_ts"]).strftime("%a %I:%M %p").replace(" 0", " ")
        parts.append(f"{r['text']} ({when})")
    return "Your reminders: " + "; ".join(parts) + "."


def _cancel_reminder(query):
    n = memory.cancel_reminder(query)
    if n == 0:
        return "I couldn't find a matching reminder to cancel."
    return f"Cancelled {n} reminder{'s' if n != 1 else ''}."


def handle(match, text):
    low = text.lower().strip()

    if re.match(r"^what are my reminders\??$|^(?:list|show) (?:my )?reminders\??$", low):
        return _list_reminders()

    m = re.match(r"^cancel (?:the |my )?reminder (?:about |for |to )?(.+)$", low)
    if m:
        return _cancel_reminder(m.group(1))

    m = re.match(r"^remind me to (.+)$", low) or re.match(r"^set (?:a |an )?reminder (?:to |that )?(.+)$", low)
    if m:
        return _add_reminder(m.group(1))

    return None
