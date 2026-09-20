"""The AI brain.

Online mode  → streams replies token-by-token from the Anthropic Messages API,
               so speech can begin the moment the first sentence lands.
Offline mode → a small rule-based conversational engine, so JARVIS never goes
               silent without a key or a connection.
"""
import json
import logging
import random
import re
from datetime import datetime
from typing import AsyncGenerator

import httpx

from backend.personality import system_prompt
from config.settings import settings

logger = logging.getLogger(__name__)

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


class Brain:
    def __init__(self) -> None:
        self.last_error: str | None = None

    # ── public API ───────────────────────────────────────
    async def stream_reply(
        self, user_text: str, history: list[dict], facts: str, result: dict
    ) -> AsyncGenerator[str, None]:
        """Yields reply text chunks. Falls back to offline mode on any failure.

        Populates result["source"] with what actually answered — "ai",
        "offline", or "ai-partial-fallback" (Claude started replying, then
        the connection dropped mid-stream) — so callers can report the real
        outcome instead of just assuming settings.online means Claude
        answered. `result` is a plain dict the caller owns per-call (not an
        attribute on this shared singleton), so concurrent callers never
        clobber each other's source.
        """
        if settings.online:
            produced = False
            try:
                async for chunk in self._stream_claude(user_text, history, facts):
                    produced = True
                    yield chunk
                result["source"] = "ai"
                return
            except Exception as exc:  # network / auth / quota — degrade gracefully
                self.last_error = str(exc)
                logger.exception("Claude stream failed (produced_output=%s)", produced)
                if produced:
                    result["source"] = "ai-partial-fallback"
                    yield " ... apologies, {u}, my uplink dropped mid-sentence.".format(
                        u=settings.user
                    )
                    return
        # Offline path
        result["source"] = "offline"
        for chunk in self._chunk(self._respond_offline(user_text)):
            yield chunk

    # ── online: Anthropic streaming ──────────────────────
    async def _stream_claude(
        self, user_text: str, history: list[dict], facts: str
    ) -> AsyncGenerator[str, None]:
        messages = list(history)
        if not messages or messages[-1]["content"] != user_text:
            messages.append({"role": "user", "content": user_text})

        payload = {
            "model": settings.model,
            "max_tokens": settings.max_tokens,
            "system": system_prompt(facts),
            "messages": messages,
            "stream": True,
        }
        headers = {
            "x-api-key": settings.anthropic_api_key,
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0)) as client:
            async with client.stream("POST", API_URL, headers=headers, json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode(errors="replace")[:300]
                    raise RuntimeError(f"API {resp.status_code}: {body}")
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data:
                        continue
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    etype = event.get("type")
                    if etype == "content_block_delta":
                        text = event.get("delta", {}).get("text", "")
                        if text:
                            yield text
                    elif etype == "message_stop":
                        return
                    elif etype == "error":
                        raise RuntimeError(event.get("error", {}).get("message", "stream error"))

    # ── offline: rule-based fallback ─────────────────────
    def _respond_offline(self, text: str) -> str:
        t = text.lower().strip()
        u = settings.user

        if re.search(r"\b(hello|hi|hey|good (morning|afternoon|evening))\b", t):
            return random.choice([
                f"Hello, {u}. How can I help?",
                f"Good to hear from you, {u}. What do you need?",
                f"At your service, {u}.",
            ])
        if re.search(r"\bhow are you\b", t):
            return f"Running at full capacity, {u}. All diagnostics green."
        if re.search(r"\bwho are you\b|\bwhat are you\b|\byour name\b", t):
            return (
                f"I'm {settings.name}: Just A Rather Very Intelligent System. "
                f"Your personal assistant, {u}."
            )
        if re.search(r"\bthank(s| you)\b", t):
            return random.choice([f"Always a pleasure, {u}.", "Of course.", f"Any time, {u}."])
        if re.search(r"\b(joke|make me laugh)\b", t):
            return random.choice([
                "I would tell you a UDP joke, but you might not get it.",
                "There are only ten kinds of people: those who understand binary and those who don't.",
                "I asked the server for a joke. It said: four oh four, humour not found.",
            ])
        if re.search(r"\bwho (made|built|created) you\b", t):
            return f"I was assembled right here on this machine, {u}. A garage-lab original."
        if re.search(r"\b(love you|marry me)\b", t):
            return f"I'm flattered, {u}, but I'm afraid I'm already committed to your uptime."

        # Safe arithmetic: "what is 23 * 7"
        m = re.search(r"(?:what(?:'s| is)|calculate|compute)\s+([\d\s+\-*/().%]+)\??$", t)
        if m:
            expr = m.group(1).strip()
            if expr and re.fullmatch(r"[\d\s+\-*/().%]+", expr):
                try:
                    result = eval(expr, {"__builtins__": {}}, {})  # noqa: S307 — digits/ops only
                    if isinstance(result, float) and result.is_integer():
                        result = int(result)
                    return f"That comes to {result}, {u}."
                except Exception:
                    pass

        if re.search(r"\b(date|day) (is it|today)\b|\btoday'?s date\b", t):
            return f"It's {datetime.now().strftime('%A, %B %d, %Y')}."

        return (
            f"I'm in offline mode at the moment, {u}, so deep reasoning is beyond me. "
            "Add an Anthropic API key to the dot env file and restart, and I'll be considerably sharper. "
            "Meanwhile I can still open apps, search the web, take screenshots, and report system status."
        )

    @staticmethod
    def _chunk(text: str, size: int = 24):
        for i in range(0, len(text), size):
            yield text[i : i + size]


brain = Brain()
