"""Smart-home plugin — Home Assistant integration.

Reads (status queries) work whenever HA is configured. Any state-changing
command (turn on/off, dim) requires JARVIS_ALLOW_SMARTHOME=true; locks
additionally require JARVIS_ALLOW_LOCKS=true on top of that — unlocking a
door remotely is materially higher-risk than toggling a light, especially
now that /ws is reachable from any authenticated device on the LAN, not
just this machine.

Two patterns are deliberately excluded from matching here so this plugin
never shadows an existing built-in command:
  - "lock/unlock the computer/pc/screen/system/machine" stays with
    commands.py's existing OS lock-screen command.
  - "set the volume to N percent" stays with commands.py's existing
    volume command.
"""
import re

from backend import smarthome
from config.settings import settings

NAME = "smarthome"

_NOT_A_DEVICE = r"computer|pc|screen|system|machine"

PATTERNS = [
    r"^turn (on|off) (?:the )?(.+)$",
    r"^switch (on|off) (?:the )?(.+)$",
    r"^(?:dim|set) (?!(?:the )?volume\b)(?:the )?(.+?) (?:to |brightness to )?(\d{1,3})\s*(?:percent|%)$",
    rf"^lock (?!(?:the |my )?(?:{_NOT_A_DEVICE})\b)(?:the )?(.+)$",
    r"^unlock (?:the )?(.+)$",
    r"^(?:is|are) (?:the )?(.+?) (?:on|off|locked|unlocked)\??$",
    r"^(?:what'?s|what is) the status of (?:the )?(.+)$",
]


def _not_configured():
    return "Home Assistant isn't configured yet — set HA_BASE_URL and HA_TOKEN in the dot env file."


def _writes_locked():
    return ("Smart home control is locked, as a safety measure. "
            "Set JARVIS underscore ALLOW underscore SMARTHOME to true in the dot env file to enable it.")


def _locks_locked():
    return ("Lock control is locked, as a safety measure. It needs both JARVIS underscore "
            "ALLOW underscore SMARTHOME and JARVIS underscore ALLOW underscore LOCKS set to "
            "true in the dot env file.")


def _friendly(entity, fallback):
    return (entity.get("attributes") or {}).get("friendly_name") or fallback


def _turn(direction, name):
    if not settings.allow_smarthome:
        return _writes_locked()
    try:
        entity = smarthome.find_entity(name)
    except smarthome.HomeAssistantError as exc:
        return f"I couldn't reach Home Assistant: {exc}"
    if entity is None:
        return f"I couldn't find a device called {name}."
    entity_id = entity["entity_id"]
    domain = entity_id.split(".")[0]
    try:
        smarthome.call_service(domain, "turn_on" if direction == "on" else "turn_off", entity_id)
    except smarthome.HomeAssistantError as exc:
        return f"I couldn't reach Home Assistant to control {name}: {exc}"
    return f"Turned {direction} {_friendly(entity, name)}."


def _dim(name, percent):
    if not settings.allow_smarthome:
        return _writes_locked()
    percent = max(0, min(100, int(percent)))
    try:
        entity = smarthome.find_entity(name, domain_hint="light")
    except smarthome.HomeAssistantError as exc:
        return f"I couldn't reach Home Assistant: {exc}"
    if entity is None:
        return f"I couldn't find a light called {name}."
    try:
        smarthome.call_service("light", "turn_on", entity["entity_id"], brightness_pct=percent)
    except smarthome.HomeAssistantError as exc:
        return f"I couldn't reach Home Assistant: {exc}"
    return f"Set {_friendly(entity, name)} to {percent} percent."


def _lock(action, name):
    if not (settings.allow_smarthome and settings.allow_locks):
        return _locks_locked()
    try:
        entity = smarthome.find_entity(name, domain_hint="lock")
    except smarthome.HomeAssistantError as exc:
        return f"I couldn't reach Home Assistant: {exc}"
    if entity is None:
        return f"I couldn't find a lock called {name}."
    try:
        smarthome.call_service("lock", action, entity["entity_id"])
    except smarthome.HomeAssistantError as exc:
        return f"I couldn't reach Home Assistant to {action} {name}: {exc}"
    return f"{'Locked' if action == 'lock' else 'Unlocked'} {_friendly(entity, name)}."


def _status(name):
    try:
        entity = smarthome.find_entity(name)
    except smarthome.HomeAssistantError as exc:
        return f"I couldn't reach Home Assistant: {exc}"
    if entity is None:
        return f"I couldn't find a device called {name}."
    return f"{_friendly(entity, name)} is {entity.get('state', 'unknown')}."


def handle(match, text):
    if not smarthome.configured():
        return _not_configured()

    low = text.lower().strip()

    m = re.match(r"^turn (on|off) (?:the )?(.+)$", low) or re.match(r"^switch (on|off) (?:the )?(.+)$", low)
    if m:
        return _turn(m.group(1), m.group(2).strip())

    m = re.match(
        r"^(?:dim|set) (?!(?:the )?volume\b)(?:the )?(.+?) (?:to |brightness to )?(\d{1,3})\s*(?:percent|%)$",
        low,
    )
    if m:
        return _dim(m.group(1).strip(), m.group(2))

    m = re.match(rf"^lock (?!(?:the |my )?(?:{_NOT_A_DEVICE})\b)(?:the )?(.+)$", low)
    if m:
        return _lock("lock", m.group(1).strip())

    m = re.match(r"^unlock (?:the )?(.+)$", low)
    if m:
        return _lock("unlock", m.group(1).strip())

    m = re.match(r"^(?:is|are) (?:the )?(.+?) (?:on|off|locked|unlocked)\??$", low)
    if m:
        return _status(m.group(1).strip())

    m = re.match(r"^(?:what'?s|what is) the status of (?:the )?(.+)$", low)
    if m:
        return _status(m.group(1).strip())

    return None
