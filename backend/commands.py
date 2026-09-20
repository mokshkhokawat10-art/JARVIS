"""Intent router.

Fast, deterministic commands that should never wait on an AI round-trip.
Supports chaining: "take a screenshot and open youtube".
Returns a spoken reply string, or None to fall through to the brain.
"""
import logging
import random
import re
from datetime import datetime

from backend import automation
from backend.memory import memory
from backend.system_monitor import spoken_status
from config.settings import settings

logger = logging.getLogger(__name__)

CHAIN_SPLIT = re.compile(r"\s+(?:and then|then|after that|and)\s+", re.I)


def _time(_m) -> str:
    now = datetime.now()
    return f"It's {now.strftime('%I:%M %p').lstrip('0')}."


def _date(_m) -> str:
    return f"Today is {datetime.now().strftime('%A, %B %d, %Y')}."


def _remember(m) -> str:
    fact = m.group(1).strip()
    memory.add_fact(fact)
    return random.choice([
        f"Noted, {settings.user}. I'll remember that {fact}.",
        f"Committed to memory: {fact}.",
        f"Filed away, {settings.user}.",
    ])


def _recall(_m) -> str:
    facts = memory.all_facts()
    if not facts:
        return f"My memory banks are empty so far, {settings.user}. Tell me to remember something."
    if len(facts) == 1:
        return f"Just one thing so far: {facts[0]}"
    listed = " ".join(f"{i + 1}: {f}" for i, f in enumerate(facts[-8:]))
    return f"I'm holding {len(facts)} memories. The latest are — {listed}"


def _forget(m) -> str:
    n = memory.forget(m.group(1))
    if n == 0:
        return "I couldn't find a matching memory to delete."
    return f"Done. {n} memor{'y' if n == 1 else 'ies'} erased."


def _volume_set(m) -> str:
    return automation.set_volume(int(m.group(1)))


# Ordered: first match wins. Patterns are matched against lowercase text.
INTENTS: list[tuple[re.Pattern, object]] = [
    # time & date (worldclock plugin handles "time in <city>" before we get here)
    (re.compile(r"^(?:hey |ok |okay )?(?:what(?:'s| is) the )?time(?: is it)?(?: right now)?[\?\.\!]*$"), _time),
    (re.compile(r"^what time is it[\?\.\!]*$"), _time),
    (re.compile(r"^(?:what(?:'s| is) (?:the|today'?s) )?date(?: today)?[\?\.\!]*$|^what day is (?:it|today)[\?\.\!]*$"), _date),

    # memory
    (re.compile(r"^remember (?:that )?(.+)$"), _remember),
    (re.compile(r"^what do you remember(?: about me)?[\?\.\!]*$|^(?:list|show) (?:your )?memor(?:y|ies)[\?\.\!]*$"), _recall),
    (re.compile(r"^forget (?:about |that )?(.+)$"), _forget),

    # system
    (re.compile(r"^(?:system |give me a )?status(?: report)?[\?\.\!]*$|^(?:run )?diagnostics[\?\.\!]*$|^how(?:'s| is) (?:the|my) (?:system|computer|pc)(?: doing)?[\?\.\!]*$"),
     lambda m: spoken_status()),
    (re.compile(r"^(?:take|capture|grab) a screenshot$|^screenshot$"), lambda m: automation.screenshot()),

    # volume
    (re.compile(r"^(?:set )?(?:the )?volume (?:to )?(\d{1,3})(?: ?percent| ?%)?$"), _volume_set),
    (re.compile(r"^(?:turn (?:the )?volume up|volume up|louder|turn it up)$"), lambda m: automation.nudge_volume("up")),
    (re.compile(r"^(?:turn (?:the )?volume down|volume down|quieter|softer|turn it down)$"), lambda m: automation.nudge_volume("down")),
    (re.compile(r"^(?:mute|unmute|mute (?:the )?(?:sound|audio|volume))$"), lambda m: automation.nudge_volume("mute")),

    # web & media
    (re.compile(r"^(?:search(?: the web)?(?: for)?|google|look up) (.+)$"), lambda m: automation.web_search(m.group(1))),
    (re.compile(r"^play (.+)$"), lambda m: automation.play_media(m.group(1))),
    (re.compile(r"^(?:open|launch|start|go to) (.+)$"), lambda m: automation.open_anything(m.group(1))),

    # power — gated in automation by JARVIS_ALLOW_POWER
    (re.compile(r"^(?:shut ?down|power off)(?: (?:the |my )?(?:computer|pc|system|machine))?$"), lambda m: automation.power("shutdown")),
    (re.compile(r"^(?:restart|reboot)(?: (?:the |my )?(?:computer|pc|system|machine))?$"), lambda m: automation.power("restart")),
    (re.compile(r"^(?:sleep|suspend) (?:the |my )?(?:computer|pc|system|machine)$"), lambda m: automation.power("sleep")),
    (re.compile(r"^lock (?:the |my )?(?:computer|pc|screen|system|machine)$"), lambda m: automation.power("lock")),
]


def _clean(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"^(?:please |could you |can you |would you )", "", t)
    t = re.sub(r"[\?\.\!]+$", "", t).strip()
    return t


def _match_single(text: str) -> str | None:
    for pattern, handler in INTENTS:
        m = pattern.match(text)
        if m:
            try:
                return handler(m)
            except Exception:
                logger.exception("Command handler failed for %r", text)
                return f"That command hit a snag, {settings.user}."
    return None


def try_handle(raw_text: str) -> str | None:
    text = _clean(raw_text)
    if not text:
        return None

    # 1) chained commands first — "open youtube and search for lofi".
    #    Only fires when EVERY part is a recognised command, so phrases like
    #    "remember that X and Y" fall through untouched.
    parts = [p.strip() for p in CHAIN_SPLIT.split(text) if p.strip()]
    if len(parts) > 1:
        replies = [_match_single(p) for p in parts]
        if all(r is not None for r in replies):
            return " ".join(replies)

    # 2) whole phrase as one command
    return _match_single(text)
