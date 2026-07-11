"""Plugin architecture.

A plugin is any folder inside /plugins containing a plugin.py that defines:

    NAME        = "my_plugin"
    PATTERNS    = [r"regex with (capture) groups", ...]   # lowercase input
    def handle(match, text) -> str:                       # spoken reply

Plugins are sandbox-light: they run in-process, so only install ones you trust.
"""
from __future__ import annotations

import importlib.util
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from config.settings import settings

log = logging.getLogger("jarvis.plugins")


@dataclass
class Plugin:
    name: str
    patterns: list[re.Pattern]
    handler: object  # callable(match, text) -> str


class PluginManager:
    def __init__(self) -> None:
        self.plugins: list[Plugin] = []
        self.load_all()

    def load_all(self) -> None:
        self.plugins.clear()
        root: Path = settings.plugins_dir
        if not root.exists():
            return
        for folder in sorted(root.iterdir()):
            entry = folder / "plugin.py"
            if not entry.is_file():
                continue
            try:
                spec = importlib.util.spec_from_file_location(f"jarvis_plugin_{folder.name}", entry)
                mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
                spec.loader.exec_module(mod)  # type: ignore[union-attr]
                patterns = [re.compile(p, re.IGNORECASE) for p in getattr(mod, "PATTERNS", [])]
                handler = getattr(mod, "handle", None)
                if patterns and callable(handler):
                    self.plugins.append(Plugin(getattr(mod, "NAME", folder.name), patterns, handler))
                    log.info("Loaded plugin: %s", folder.name)
            except Exception as exc:
                log.error("Failed to load plugin %s: %s", folder.name, exc)

    def try_handle(self, text: str) -> str | None:
        for plugin in self.plugins:
            for pattern in plugin.patterns:
                m = pattern.search(text)
                if m:
                    try:
                        return str(plugin.handler(m, text))
                    except Exception as exc:
                        return f"The {plugin.name} plugin hit an error: {exc}"
        return None

    def list_names(self) -> list[str]:
        return [p.name for p in self.plugins]


plugin_manager = PluginManager()
