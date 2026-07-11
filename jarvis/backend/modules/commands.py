"""Smart command understanding.

Routes user text to local capabilities (automation, monitoring, memory, plugins)
BEFORE falling back to the AI brain for open conversation.

Supports command chaining: "open youtube and take a screenshot".
Returns None when the text is conversational (no local intent matched).
"""
from __future__ import annotations

import re

from backend.core.memory import memory
from backend.modules import automation, system_monitor
from backend.plugins_loader import plugin_manager

_CHAIN_SPLIT = re.compile(r"\b(?:and then|then|and also|, and|; )\b", re.IGNORECASE)


def _route_single(text: str) -> str | None:
    t = text.lower().strip().rstrip(".!?")

    # ---- plugins get first refusal
    plugin_result = plugin_manager.try_handle(t)
    if plugin_result is not None:
        return plugin_result

    # ---- memory
    m = re.search(r"\bremember (?:that )?(.+)", t)
    if m:
        memory.remember(m.group(1))
        return f"Noted. I'll remember that {m.group(1)}."
    m = re.search(r"\bforget (?:about |that )?(.+)", t)
    if m:
        n = memory.forget(m.group(1))
        return f"Done — removed {n} memor{'y' if n == 1 else 'ies'}." if n else "I had nothing stored about that."
    if "what do you remember" in t or "what do you know about me" in t:
        facts = memory.all_facts(limit=8)
        return ("Here's what I have on file: " + "; ".join(facts) + ".") if facts \
            else "My long-term memory is empty so far. Tell me to remember something."

    # ---- system monitoring
    if any(p in t for p in ("system status", "system report", "diagnostics", "how's the system",
                            "cpu usage", "ram usage", "memory usage", "battery level")):
        return system_monitor.spoken_report()
    if "internet" in t and any(w in t for w in ("check", "is", "working", "connected")):
        ok = system_monitor.snapshot(check_internet=True)["internet"]
        return "Internet connection is live and stable." if ok else "We appear to be offline."

    # ---- automation
    m = re.search(r"\b(?:open|launch|start|run) (?:the )?(?:app(?:lication)? )?([\w .+-]+)", t)
    if m:
        target = m.group(1).strip()
        if target in automation.SITE_MAP or "." in target or target in ("website", "site"):
            return automation.open_website(target)
        if target in automation.APP_MAP:
            return automation.open_app(target)
        # heuristics: known sites words → website, else try app
        return automation.open_app(target)
    m = re.search(r"\b(?:go to|visit|browse) ([\w.-]+)", t)
    if m:
        return automation.open_website(m.group(1))
    m = re.search(r"\bsearch (?:the web |google |internet )?(?:for )?(.+)", t)
    if m:
        return automation.web_search(m.group(1))
    m = re.search(r"\bplay (.+)", t)
    if m:
        return automation.play_media(m.group(1))
    if "screenshot" in t:
        return automation.take_screenshot()
    if "clipboard" in t:
        return automation.read_clipboard()

    m = re.search(r"\bvolume (?:to )?(\d{1,3})", t)
    if m:
        return automation.set_volume(m.group(1))
    if "volume up" in t or "increase volume" in t or "louder" in t:
        return automation.set_volume("up")
    if "volume down" in t or "decrease volume" in t or "quieter" in t:
        return automation.set_volume("down")
    if re.search(r"\bmute\b", t):
        return automation.set_volume("mute")

    m = re.search(r"\bopen (?:folder|file|path) (.+)", t)
    if m:
        return automation.open_path(m.group(1))

    if re.search(r"\b(shut ?down|power off) (?:the )?(?:pc|computer|system)\b", t):
        return automation.power("shutdown")
    if re.search(r"\brestart (?:the )?(?:pc|computer|system)\b", t):
        return automation.power("restart")
    if re.search(r"\b(?:sleep|suspend) (?:the )?(?:pc|computer|system)\b", t):
        return automation.power("sleep")

    return None  # conversational → hand to the brain


_CHAIN_SPLIT_AGGR = re.compile(r"\b(?:and then|and also|then|and|; )\b", re.IGNORECASE)


def _route_parts(parts: list[str]) -> tuple[int, list[str]]:
    results = [r for p in parts if (r := _route_single(p)) is not None]
    return len(results), results


def route(text: str) -> str | None:
    """Handle possibly-chained commands. Returns combined result or None.

    Tries an aggressive split on 'and'/'then' and keeps it only if it matches
    MORE commands than the conservative parse — so "search for cats and dogs"
    stays one search, but "open youtube and take a screenshot" becomes two.
    """
    conservative = [p.strip() for p in _CHAIN_SPLIT.split(text) if p.strip()]
    aggressive = [p.strip() for p in _CHAIN_SPLIT_AGGR.split(text) if p.strip()]

    n_cons, r_cons = _route_parts(conservative)
    if len(aggressive) > len(conservative):
        n_aggr, r_aggr = _route_parts(aggressive)
        if n_aggr == len(aggressive) and n_aggr > n_cons:
            return " ".join(r_aggr)
    return " ".join(r_cons) if r_cons else None
