"""World clock plugin — answers "what's the time in <city>?"."""
from datetime import datetime

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

NAME = "worldclock"
PATTERNS = [r"time (?:is it )?in ([a-z\s]+?)(?: right now)?[\?\.\!]*$"]

CITY_TZ = {
    "tokyo": "Asia/Tokyo", "london": "Europe/London", "paris": "Europe/Paris",
    "new york": "America/New_York", "los angeles": "America/Los_Angeles",
    "san francisco": "America/Los_Angeles", "chicago": "America/Chicago",
    "delhi": "Asia/Kolkata", "new delhi": "Asia/Kolkata", "mumbai": "Asia/Kolkata",
    "jaipur": "Asia/Kolkata", "bangalore": "Asia/Kolkata", "kolkata": "Asia/Kolkata",
    "dubai": "Asia/Dubai", "singapore": "Asia/Singapore", "hong kong": "Asia/Hong_Kong",
    "beijing": "Asia/Shanghai", "shanghai": "Asia/Shanghai", "seoul": "Asia/Seoul",
    "sydney": "Australia/Sydney", "melbourne": "Australia/Melbourne",
    "berlin": "Europe/Berlin", "madrid": "Europe/Madrid", "rome": "Europe/Rome",
    "moscow": "Europe/Moscow", "istanbul": "Europe/Istanbul", "toronto": "America/Toronto",
    "sao paulo": "America/Sao_Paulo", "mexico city": "America/Mexico_City",
}


def handle(match, text):
    if ZoneInfo is None:
        return "World clock needs Python three point nine or newer."
    city = match.group(1).strip().lower()
    tz_name = CITY_TZ.get(city)
    if tz_name is None:
        return f"I don't have {city} in my atlas yet — add it to the worldclock plugin."
    now = datetime.now(ZoneInfo(tz_name))
    stamp = now.strftime("%I:%M %p").lstrip("0")
    day = now.strftime("%A")
    return f"It's {stamp} on {day} in {city.title()}."
