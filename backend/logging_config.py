"""Central logging setup.

Every backend module logs via `logging.getLogger(__name__)` (e.g.
"backend.brain"), a child of the "backend" logger configured here — so
call configure() once, before any backend module does real work, and
every module's calls just work with no per-module setup.

Console stays at WARNING+ so the boot banner stays readable; everything
from INFO up also goes to a rotating file so a silently-degraded request
(a bad plugin, a failed Claude call, a crashed command) leaves a trace
instead of vanishing into a generic apology with nothing to debug from.
"""
import logging
import logging.handlers

from config.settings import settings

LOG_DIR = settings.memory_dir / "logs"
LOG_FILE = LOG_DIR / "jarvis.log"

_configured = False


def configure() -> None:
    global _configured
    if _configured:
        return
    _configured = True

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)-8s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"
    ))

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.WARNING)
    console_handler.setFormatter(logging.Formatter("  [%(levelname)s] %(name)s: %(message)s"))

    backend_logger = logging.getLogger("backend")
    backend_logger.setLevel(logging.INFO)
    backend_logger.addHandler(file_handler)
    backend_logger.addHandler(console_handler)
    backend_logger.propagate = False  # don't also hand records to uvicorn's root config
