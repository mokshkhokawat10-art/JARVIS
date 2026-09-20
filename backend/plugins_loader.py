"""Hot-loadable plugin system.

A plugin is plugins/<name>/plugin.py exposing:
    NAME      str
    PATTERNS  list[str]  — regexes tested against the lowercase input
    handle(match, text) -> str  — the spoken reply

Plugins run before built-in commands and the AI brain, so they can override anything.
Reload at runtime:  POST /api/plugins/reload
"""
import importlib.util
import logging
import re
import sys
import traceback
from pathlib import Path

from config.settings import settings

logger = logging.getLogger(__name__)


class PluginManager:
    def __init__(self, plugins_dir: Path = settings.plugins_dir):
        self.dir = plugins_dir
        self.plugins: list[dict] = []
        self.errors: list[str] = []
        self.load()

    def load(self) -> None:
        self.plugins, self.errors = [], []
        if not self.dir.exists():
            return
        for folder in sorted(self.dir.iterdir()):
            plugin_file = folder / "plugin.py"
            if not folder.is_dir() or not plugin_file.exists():
                continue
            mod_name = f"jarvis_plugin_{folder.name}"
            try:
                spec = importlib.util.spec_from_file_location(mod_name, plugin_file)
                module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
                sys.modules[mod_name] = module
                spec.loader.exec_module(module)  # type: ignore[union-attr]
                patterns = [re.compile(p, re.I) for p in getattr(module, "PATTERNS", [])]
                self.plugins.append({
                    "name": getattr(module, "NAME", folder.name),
                    "patterns": patterns,
                    "handle": module.handle,
                })
            except Exception:
                logger.exception("Failed to load plugin %r", folder.name)
                self.errors.append(f"{folder.name}: {traceback.format_exc(limit=1)}")

    def try_handle(self, text: str) -> str | None:
        low = text.lower().strip()
        for plugin in self.plugins:
            for pattern in plugin["patterns"]:
                match = pattern.search(low)
                if match:
                    try:
                        reply = plugin["handle"](match, text)
                        if reply:
                            return str(reply)
                    except Exception:
                        logger.exception("Plugin %r raised handling %r", plugin["name"], text)
                        return f"The {plugin['name']} plugin raised an error, {settings.user}."
        return None

    def reload(self) -> list[str]:
        self.load()
        return [p["name"] for p in self.plugins]


plugins = PluginManager()
