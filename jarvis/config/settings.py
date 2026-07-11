"""Central configuration. Reads .env if present, falls back to sane defaults."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass
class Settings:
    # Server
    host: str = os.getenv("JARVIS_HOST", "0.0.0.0")
    port: int = int(os.getenv("JARVIS_PORT", "8765"))

    # AI brain
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    ai_model: str = os.getenv("JARVIS_MODEL", "claude-sonnet-4-6")
    max_tokens: int = int(os.getenv("JARVIS_MAX_TOKENS", "1024"))

    # Identity
    assistant_name: str = os.getenv("JARVIS_NAME", "JARVIS")
    user_name: str = os.getenv("JARVIS_USER", "Sir")
    wake_words: list = field(default_factory=lambda: [
        w.strip().lower()
        for w in os.getenv("JARVIS_WAKE_WORDS", "jarvis,hey jarvis").split(",")
        if w.strip()
    ])

    # Paths
    root: Path = ROOT
    memory_db: Path = ROOT / "memory" / "jarvis_memory.db"
    plugins_dir: Path = ROOT / "plugins"
    frontend_dir: Path = ROOT / "frontend"

    # Behaviour
    allow_power_commands: bool = os.getenv("JARVIS_ALLOW_POWER", "false").lower() == "true"
    history_context_turns: int = int(os.getenv("JARVIS_CONTEXT_TURNS", "12"))


settings = Settings()
settings.memory_db.parent.mkdir(parents=True, exist_ok=True)
