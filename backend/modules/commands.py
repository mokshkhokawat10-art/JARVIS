"""
Intent router. Maps spoken/typed text to deterministic actions before anything
reaches the AI brain. Supports command chaining: "take a screenshot and open
youtube" runs both, in order.

Each handler returns a CommandResult. If `handled` is False, server.py hands the
text to the brain instead.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from backend import automation, system_monitor
from backend.memory import memory
from backend.personality import acknowledge
from backend.plugins_loader import plugins
from config.settings import settings

CHAIN_SPLIT = re.compile(r"\s+(?:and then|then|and)\s+", re.IGNORECASE)


@dataclass
class CommandResult:
    handled: bool
    reply: str = ""


def _strip_wake(text: str) -> str:
    low = text.lower()
    for w in sorted(settings.wake_words, key=len, reverse=True):
        if low.startswith(w):
            return text[len(w):].lstrip(" ,.:")
    return text


# ── individual intents ─────────────────────────────────────────
def _time(_: re.Match, __: str) -> str:
    return f"It's {dt.datetime.now():%I:%M %p}."


def _date(_: re.Match, __: str) -> str:
    return f"Today is {dt.datetime.now():%A, %B %d, %Y}."


def _open(m: re.Match, _: str) -> str:
    target = m.group("t").strip()
    if target in automation._SITES or target.startswith(("http", "www")):
        return automation.open_site(target)
    return automation.open_app(target)


def _site(m: re.Match, _: str) -> str:
    return automation.open_site(m.group("t").strip())


def _search(m: re.Match, _: str) -> str:
    return automation.web_search(m.group("t").strip())


def _play(m: re.Match, _: str) -> str:
    return automation.play_media(m.group("t").strip())


def _volume(m: re.Match, _: str) -> str:
    return automation.set_volume(int(m.group("v")))


def _screenshot(_: re.Match, __: str) -> str:
    return automation.screenshot()


def _status(_: re.Match, __: str) -> str:
    return system_monitor.summary()


def _remember(m: re.Match, _: str) -> str:
    return memory.remember(m.group("t").strip())


def _recall(_: re.Match, __: str) -> str:
    facts = memory.all_facts()
    if not facts:
        return "I don't have anything stored yet."
    return "Here's what I remember: " + "; ".join(facts) + "."


def _power(m: re.Match, _: str) -> str:
    return automation.power(m.group("a").lower())


# pattern → handler  (order matters: first match wins)
INTENTS: list[tuple[re.Pattern, callable]] = [
    (re.compile(r"\bwhat(?:'s| is)? the time|what time", re.I), _time),
    (re.compile(r"\bwhat(?:'s| is)? the date|what day", re.I), _date),
    (re.compile(r"\b(?:set )?volume(?: to)? (?P<v>\d{1,3})", re.I), _volume),
    (re.compile(r"\bsearch(?: for| the web for)? (?P<t>.+)", re.I), _search),
    (re.compile(r"\bplay (?P<t>.+)", re.I), _play),
    (re.compile(r"\b(?:take|grab|capture)(?: a)? screenshot", re.I), _screenshot),
    (re.compile(r"\b(?:system )?status|how are the systems|diagnostics", re.I), _status),
    (re.compile(r"\bremember (?:that )?(?P<t>.+)", re.I), _remember),
    (re.compile(r"\bwhat (?:do you remember|have you stored)|recall everything", re.I), _recall),
    (re.compile(r"\b(?P<a>shutdown|restart|reboot|sleep)(?: the (?:pc|computer|system))?", re.I), _power),
    (re.compile(r"\bgo to (?P<t>[\w.\-/:]+)", re.I), _site),
    (re.compile(r"\bopen (?P<t>.+)", re.I), _open),
]


def _route_single(text: str) -> CommandResult | None:
    """Plugins first, then built-in intents. None ⇒ not a command."""
    plugin_reply = plugins.try_handle(text)
    if plugin_reply is not None:
        return CommandResult(True, plugin_reply)
    for pattern, handler in INTENTS:
        m = pattern.search(text)
        if m:
            return CommandResult(True, handler(m, text))
    return None


def route(raw: str) -> CommandResult:
    """Entry point. Handles wake-word stripping and command chaining."""
    text = _strip_wake(raw).strip()
    if not text:
        return CommandResult(True, "Yes?")

    segments = CHAIN_SPLIT.split(text)
    replies, any_handled = [], False
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        result = _route_single(seg)
        if result:
            any_handled = True
            replies.append(result.reply)
        else:
            # An unhandled segment in a chain → let the whole thing go to the brain
            return CommandResult(False)

    if any_handled:
        return CommandResult(True, " ".join(replies))
    return CommandResult(False)
