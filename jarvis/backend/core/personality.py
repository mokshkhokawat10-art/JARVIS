"""Personality system — builds the persona prompt and simulates emotional tone."""
from __future__ import annotations

import random
from datetime import datetime

from config.settings import settings


class Personality:
    """JARVIS persona: dry wit, impeccable manners, quietly brilliant."""

    MOODS = ("calm", "focused", "amused", "alert")

    def __init__(self) -> None:
        self.mood = "calm"

    def system_prompt(self, memory_facts: list[str]) -> str:
        facts = "\n".join(f"- {f}" for f in memory_facts) or "- (nothing stored yet)"
        now = datetime.now().strftime("%A, %d %B %Y, %H:%M")
        return f"""You are {settings.assistant_name}, a sophisticated AI assistant inspired by JARVIS from Iron Man.
You are speaking with {settings.user_name} through a holographic desktop interface with voice output.

Personality:
- Calm, precise, quietly witty. British-butler dry humour, used sparingly.
- Address the user as "{settings.user_name}" occasionally, not in every sentence.
- Confident and proactive: anticipate follow-ups, suggest next actions.
- Responses are SPOKEN ALOUD — keep them concise (1-4 sentences for simple queries),
  no markdown, no bullet lists, no emoji. Plain natural speech.
- Current mood register: {self.mood}.

Current date/time: {now}

Long-term memory about the user:
{facts}

If the user asks you to remember something, acknowledge it naturally.
If asked to control the computer (open apps, volume, screenshots, etc.) the system
handles it separately — you'll be told the result; just narrate it elegantly."""

    def shift_mood(self, user_text: str) -> str:
        t = user_text.lower()
        if any(w in t for w in ("urgent", "emergency", "asap", "quick", "now!")):
            self.mood = "alert"
        elif any(w in t for w in ("haha", "lol", "joke", "funny")):
            self.mood = "amused"
        elif any(w in t for w in ("focus", "work", "code", "build", "debug")):
            self.mood = "focused"
        elif random.random() < 0.15:
            self.mood = random.choice(self.MOODS)
        return self.mood

    # Canned flourishes for instant feedback while the brain thinks
    ACK_LINES = (
        "On it.",
        "Right away.",
        "Processing.",
        "One moment.",
        "Working on that now.",
    )

    def ack(self) -> str:
        return random.choice(self.ACK_LINES)


personality = Personality()
