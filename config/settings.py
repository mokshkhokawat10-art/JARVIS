"""Central configuration. Reads .env from the project root with safe defaults."""
import os
import platform
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(value: str | None, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _wake_words(value: str | None) -> list[str]:
    raw = value or "jarvis,hey jarvis"
    words = [w.strip().lower() for w in raw.split(",") if w.strip()]
    return words or ["jarvis"]


@dataclass
class Settings:
    # AI brain
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "").strip()
    model: str = os.getenv("JARVIS_MODEL", "claude-sonnet-4-6").strip()
    max_tokens: int = _int(os.getenv("JARVIS_MAX_TOKENS"), 1024)

    # Identity
    name: str = os.getenv("JARVIS_NAME", "JARVIS").strip() or "JARVIS"
    user: str = os.getenv("JARVIS_USER", "Sir").strip() or "Sir"
    wake_words: list[str] = field(default_factory=lambda: _wake_words(os.getenv("JARVIS_WAKE_WORDS")))

    # Server
    host: str = os.getenv("JARVIS_HOST", "0.0.0.0").strip() or "0.0.0.0"
    port: int = _int(os.getenv("JARVIS_PORT"), 8765)

    # Safety / behaviour
    allow_power: bool = _bool(os.getenv("JARVIS_ALLOW_POWER"), False)
    context_turns: int = _int(os.getenv("JARVIS_CONTEXT_TURNS"), 12)

    # Paths
    root: Path = ROOT
    frontend_dir: Path = ROOT / "frontend"
    plugins_dir: Path = ROOT / "plugins"
    memory_dir: Path = ROOT / "memory"

    platform: str = platform.system()  # 'Windows' | 'Darwin' | 'Linux'

    @property
    def online(self) -> bool:
        return bool(self.anthropic_api_key)


settings = Settings()
settings.memory_dir.mkdir(exist_ok=True)
