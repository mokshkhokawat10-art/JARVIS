"""
The conversational brain.

Online  : streams from the Anthropic Messages API (Server-Sent Events) so the UI
          can render tokens as they arrive.
Offline : a small rule-based responder so JARVIS still feels alive with no key.

Both paths are async generators yielding text chunks, so server.py treats them
identically.
"""
from __future__ import annotations

import json
import random
import re
from typing import AsyncGenerator

import httpx

from backend import personality
from backend.memory import memory
from config.settings import settings

API_URL = "AQ.Ab8RN6JyJ5BFTOjIDIJSXtYy5y8_RErZreif2BJnbI7X1aVsoQ"
API_VERSION = "2023-06-01"


async def respond(user_text: str) -> AsyncGenerator[str, None]:
    if settings.online:
        try:
            async for chunk in _respond_online(user_text):
                yield chunk
            return
        except Exception as exc:  # noqa: BLE001 — fall back rather than fail
            yield f"(brain offline: {exc}) "
    for chunk in _respond_offline(user_text):
        yield chunk


async def _respond_online(user_text: str) -> AsyncGenerator[str, None]:
    history = memory.recent()
    messages = [{"role": h["role"], "content": h["content"]} for h in history]
    messages.append({"role": "user", "content": user_text})

    system = personality.system_prompt()
    facts = memory.context_facts()
    if facts:
        system += "\n\n" + facts

    payload = {
        "model": settings.model,
        "max_tokens": settings.max_tokens,
        "system": system,
        "messages": messages,
        "stream": True,
    }
    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": API_VERSION,
        "content-type": "application/json",
    }

    async with httpx.AsyncClient(timeout=60) as client:
        async with client.stream("POST", API_URL, headers=headers, json=payload) as r:
            if r.status_code != 200:
                body = (await r.aread()).decode("utf-8", "ignore")
                raise RuntimeError(f"API {r.status_code}: {body[:160]}")
            async for line in r.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                try:
                    event = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "content_block_delta":
                    delta = event.get("delta", {})
                    if delta.get("type") == "text_delta":
                        yield delta.get("text", "")


# ── Offline fallback ───────────────────────────────────────────
_SMALL_TALK = [
    (r"\b(hello|hi|hey)\b", ["Hello, {user}.", "Hi there. What can I do?"]),
    (r"how are you", ["Running at full capacity, thank you.", "Operational and ready, {user}."]),
    (r"thank", ["Any time, {user}.", "My pleasure."]),
    (r"who are you", ["I'm {name}, your assistant. Offline at the moment, but still useful."]),
    (r"\b(bye|goodbye|good night)\b", ["Goodbye, {user}.", "Standing by whenever you need me."]),
    (r"joke", ["I'd tell you a UDP joke, but you might not get it.",
               "There are 10 kinds of people: those who read binary and those who don't."]),
]


def _respond_offline(user_text: str):
    low = user_text.lower().strip()

    hits = memory.search(low)
    if hits and re.search(r"\b(what|do you|remember|recall)\b", low):
        yield "Here's what I have on that: " + "; ".join(hits) + "."
        return

    for pattern, replies in _SMALL_TALK:
        if re.search(pattern, low):
            yield random.choice(replies).format(name=settings.name, user=settings.user)
            return

    yield (
        f"I'm in offline mode, {settings.user}, so my conversation is limited — but commands, "
        "memory, telemetry and automation all still work. Add an Anthropic API key in .env to "
        "unlock full intelligence."
    )
