"""Background reminder scheduler.

The plugin contract (handle(match, text) -> str) is one reply per one
request — it has no way to fire on its own. This polls
memory.due_reminders() on an interval and pushes a "notify" WS message
to every connected /ws client for anything due, independent of any
request. If nobody's connected when a reminder fires, nothing is lost —
it just surfaces next time the user asks or reconnects.
"""
import asyncio
import logging
from typing import Awaitable, Callable

from backend.memory import memory

logger = logging.getLogger(__name__)

POLL_SECONDS = 25
_RECUR_INTERVAL = {"daily": 86400, "weekly": 7 * 86400}

_task: asyncio.Task | None = None


async def _loop(broadcast: Callable[[dict], Awaitable[None]]) -> None:
    while True:
        try:
            for reminder in memory.due_reminders():
                interval = _RECUR_INTERVAL.get(reminder["recurring"])
                if interval:
                    memory.mark_fired(reminder["id"], reschedule_to=reminder["due_ts"] + interval)
                else:
                    memory.mark_fired(reminder["id"])
                await broadcast({"type": "notify", "kind": "reminder", "text": reminder["text"]})
        except Exception:
            logger.exception("Reminder scheduler tick failed")
        await asyncio.sleep(POLL_SECONDS)


def start(broadcast: Callable[[dict], Awaitable[None]]) -> None:
    """Idempotent — safe to call more than once (e.g. across reloads)."""
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop(broadcast))
