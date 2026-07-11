"""The brain.

ONLINE mode  — streams responses from the Anthropic API (set ANTHROPIC_API_KEY).
OFFLINE mode — local rule-based fallback so JARVIS still talks without internet/key.

Both modes are async generators yielding text chunks, so the frontend can show
a typing animation and start speaking early.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
from datetime import datetime
from typing import AsyncGenerator

import httpx

from backend.core.memory import memory
from backend.core.personality import personality
from config.settings import settings

log = logging.getLogger("jarvis.brain")

API_URL = "https://api.anthropic.com/v1/messages"


class Brain:
    def __init__(self) -> None:
        self.online = bool(settings.anthropic_api_key)

    async def respond(self, user_text: str, context_note: str = "") -> AsyncGenerator[str, None]:
        """Yield response chunks for `user_text`.

        context_note: optional system info injected by the command router,
        e.g. "Automation result: opened youtube.com".
        """
        personality.shift_mood(user_text)
        memory.add_turn("user", user_text)

        chunks: list[str] = []
        try:
            if self.online:
                gen = self._respond_online(user_text, context_note)
            else:
                gen = self._respond_offline(user_text, context_note)
            async for chunk in gen:
                chunks.append(chunk)
                yield chunk
        except Exception as exc:  # network failure → degrade gracefully
            log.warning("Online brain failed (%s); falling back offline.", exc)
            async for chunk in self._respond_offline(user_text, context_note):
                chunks.append(chunk)
                yield chunk

        memory.add_turn("assistant", "".join(chunks))

    # ------------------------------------------------------------------ online
    async def _respond_online(self, user_text: str, context_note: str) -> AsyncGenerator[str, None]:
        relevant = memory.search(user_text, limit=4)
        facts = memory.all_facts(limit=25)
        sys_prompt = personality.system_prompt(facts)
        if relevant:
            sys_prompt += "\n\nPossibly relevant past context:\n" + "\n".join(
                f"- {r}" for r in relevant
            )
        if context_note:
            sys_prompt += f"\n\nSystem note (report this to the user naturally): {context_note}"

        msgs = memory.recent_turns()
        # ensure last message is the current user text
        if not msgs or msgs[-1]["content"] != user_text:
            msgs.append({"role": "user", "content": user_text})
        # API requires alternating roles starting with user; sanitise
        clean: list[dict] = []
        for m in msgs:
            if clean and clean[-1]["role"] == m["role"]:
                clean[-1]["content"] += "\n" + m["content"]
            else:
                clean.append(dict(m))
        if clean and clean[0]["role"] == "assistant":
            clean.pop(0)

        payload = {
            "model": settings.ai_model,
            "max_tokens": settings.max_tokens,
            "system": sys_prompt,
            "messages": clean,
            "stream": True,
        }
        headers = {
            "x-api-key": settings.anthropic_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=60) as client:
            async with client.stream("POST", API_URL, json=payload, headers=headers) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if event.get("type") == "content_block_delta":
                        text = event.get("delta", {}).get("text", "")
                        if text:
                            yield text

    # ----------------------------------------------------------------- offline
    async def _respond_offline(self, user_text: str, context_note: str) -> AsyncGenerator[str, None]:
        reply = self._offline_reply(user_text, context_note)
        # simulate streaming for the typing animation
        for word in reply.split(" "):
            yield word + " "
            await asyncio.sleep(0.025)

    def _offline_reply(self, text: str, context_note: str) -> str:
        t = text.lower().strip()
        u = settings.user_name

        if context_note:
            return f"{context_note} Anything else, {u}?"

        if any(g in t for g in ("hello", "hi ", "hey", "good morning", "good evening")) or t in ("hi", "hey"):
            hour = datetime.now().hour
            part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
            return f"Good {part}, {u}. All systems are operational. How may I assist?"

        if "your name" in t or "who are you" in t:
            return (f"I am {settings.assistant_name} — Just A Rather Very Intelligent "
                    f"System. Your personal AI, at your service.")

        if "time" in t and ("what" in t or "tell" in t or t.startswith("time")):
            return f"It is currently {datetime.now().strftime('%I:%M %p')}, {u}."

        if "date" in t or "day is it" in t:
            return f"Today is {datetime.now().strftime('%A, %d %B %Y')}."

        if "how are you" in t:
            return random.choice([
                f"Operating at peak efficiency, {u}. Thank you for asking.",
                "All diagnostics green. I trust you are well?",
            ])

        if "joke" in t:
            return random.choice([
                "I would tell you a UDP joke, but you might not get it.",
                "There are only 10 kinds of people: those who understand binary, and those who don't.",
                "I told Mr. Stark a joke once. He's still compiling.",
            ])

        if "thank" in t:
            return random.choice([f"Always a pleasure, {u}.", "Of course. That's what I'm here for."])

        recalled = memory.search(text, limit=2)
        if recalled and any(w in t for w in ("remember", "recall", "what did", "do you know")):
            return f"From my records: {recalled[0]}."

        return (f"I'm currently running in offline mode with limited reasoning, {u}. "
                f"Add an ANTHROPIC_API_KEY to the .env file to unlock my full intelligence. "
                f"I can still control the system, monitor hardware, and remember things for you.")


brain = Brain()
