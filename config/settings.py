"""
Central configuration. Reads .env once, exposes a single `settings` object
that the rest of the app imports. No secrets are hard-coded here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _list(name: str, default: str) -> list[str]:
    raw = os.getenv(name, default)
    return [w.strip().lower() for w in raw.split(",") if w.strip()]


@dataclass
class Settings:
    # AI brain
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "").strip())
    model: str = field(default_factory=lambda: os.getenv("JARVIS_MODEL", "claude-sonnet-4-6"))
    max_tokens: int = field(default_factory=lambda: _int("JARVIS_MAX_TOKENS", 1024))

    # Identity
    name: str = field(default_factory=lambda: os.getenv("JARVIS_NAME", "JARVIS"))
    user: str = field(default_factory=lambda: os.getenv("JARVIS_USER", "Sir"))
    wake_words: list[str] = field(default_factory=lambda: _list("JARVIS_WAKE_WORDS", "jarvis,hey jarvis"))

    # Server
    host: str = field(default_factory=lambda: os.getenv("JARVIS_HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: _int("JARVIS_PORT", 8765))

    # Safety / behaviour
    allow_power: bool = field(default_factory=lambda: _bool("JARVIS_ALLOW_POWER", False))
    context_turns: int = field(default_factory=lambda: _int("JARVIS_CONTEXT_TURNS", 12))

    # Paths
    root: Path = ROOT
    frontend_dir: Path = ROOT / "frontend"
    plugins_dir: Path = ROOT / "plugins"
    memory_dir: Path = ROOT / "memory"

    # Set in __post_init__ as a plain attribute (more robust across Python
    # versions than a @property on a dataclass).
    online: bool = False

    def __post_init__(self) -> None:
        self.online = bool(self.anthropic_api_key)
        self.memory_dir.mkdir(exist_ok=True)


settings = Settings()

