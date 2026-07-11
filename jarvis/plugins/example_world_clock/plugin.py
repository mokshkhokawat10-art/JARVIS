"""Example plugin: world clock + countdown announcements.

Demonstrates the full plugin contract:
  NAME      — shown in /api/status
  PATTERNS  — regexes tested against lowercase user text
  handle()  — receives the re.Match and the full text, returns spoken reply
"""
from datetime import datetime, timedelta, timezone

NAME = "world_clock"

PATTERNS = [
    r"time in ([a-z ]+)",
    r"what(?:'s| is) the utc time",
]

CITY_OFFSETS = {
    "london": 0, "new york": -5, "los angeles": -8, "tokyo": 9,
    "sydney": 11, "dubai": 4, "paris": 1, "berlin": 1,
    "mumbai": 5.5, "delhi": 5.5, "surat": 5.5, "india": 5.5,
    "singapore": 8, "beijing": 8, "moscow": 3, "sao paulo": -3,
}


def handle(match, text):
    if "utc" in text:
        return f"UTC time is {datetime.now(timezone.utc).strftime('%H:%M')}."
    city = match.group(1).strip()
    offset = CITY_OFFSETS.get(city)
    if offset is None:
        return f"I don't have {city} in my city table — edit plugins/example_world_clock/plugin.py to add it."
    local = datetime.now(timezone.utc) + timedelta(hours=offset)
    return f"In {city.title()}, it's currently {local.strftime('%I:%M %p')}."

 
  













