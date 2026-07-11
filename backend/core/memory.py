"""Memory system.

- Conversation history (every turn, persisted)
- Long-term facts ("remember that I ...")
- Lightweight semantic search: TF-style keyword scoring over stored rows.
  No external vector DB needed; swap in chromadb/sqlite-vec later if desired.
"""
from __future__ import annotations

import re
import sqlite3
import threading
import time
from collections import Counter

from config.settings import settings

_WORD = re.compile(r"[a-zA-Z0-9']+")
_STOP = {
    "the", "a", "an", "is", "are", "was", "were", "i", "you", "me", "my", "your",
    "it", "to", "of", "and", "or", "in", "on", "for", "that", "this", "with",
    "do", "does", "what", "who", "how", "when", "please", "jarvis",
}


def _tokens(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text) if w.lower() not in _STOP]


class Memory:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(settings.memory_db, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL
                )""")
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    fact TEXT NOT NULL UNIQUE
                )""")
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    ts REAL NOT NULL
                )""")

    # ---------- conversation history ----------
    def add_turn(self, role: str, content: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO history (ts, role, content) VALUES (?, ?, ?)",
                (time.time(), role, content),
            )

    def recent_turns(self, n: int | None = None) -> list[dict]:
        n = n or settings.history_context_turns
        cur = self._conn.execute(
            "SELECT role, content FROM history ORDER BY id DESC LIMIT ?", (n,)
        )
        rows = cur.fetchall()[::-1]
        return [{"role": r, "content": c} for r, c in rows]

    # ---------- long-term facts ----------
    def remember(self, fact: str) -> None:
        fact = fact.strip().rstrip(".")
        if not fact:
            return
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO facts (ts, fact) VALUES (?, ?)",
                (time.time(), fact),
            )

    def forget(self, query: str) -> int:
        q_tokens = set(_tokens(query))
        if not q_tokens:
            return 0
        removed = 0
        with self._lock, self._conn:
            for fid, fact in self._conn.execute("SELECT id, fact FROM facts"):
                if q_tokens & set(_tokens(fact)):
                    self._conn.execute("DELETE FROM facts WHERE id = ?", (fid,))
                    removed += 1
        return removed

    def all_facts(self, limit: int = 40) -> list[str]:
        cur = self._conn.execute(
            "SELECT fact FROM facts ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [r[0] for r in cur.fetchall()]

    # ---------- semantic-ish search ----------
    def search(self, query: str, limit: int = 5) -> list[str]:
        """Keyword-overlap scoring over facts + history. Cheap but effective."""
        q = Counter(_tokens(query))
        if not q:
            return []
        scored: list[tuple[float, str]] = []
        for (fact,) in self._conn.execute("SELECT fact FROM facts"):
            score = sum(q[t] for t in _tokens(fact) if t in q)
            if score:
                scored.append((score + 1.0, fact))  # facts get priority
        for (content,) in self._conn.execute(
            "SELECT content FROM history ORDER BY id DESC LIMIT 500"
        ):
            score = sum(q[t] for t in _tokens(content) if t in q)
            if score:
                scored.append((float(score), content))
        scored.sort(key=lambda x: -x[0])
        seen, out = set(), []
        for _, text in scored:
            if text not in seen:
                seen.add(text)
                out.append(text)
            if len(out) >= limit:
                break
        return out

    # ---------- preferences ----------
    def set_pref(self, key: str, value: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO preferences (key, value, ts) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, ts=excluded.ts",
                (key, value, time.time()),
            )

    def get_pref(self, key: str, default: str = "") -> str:
        cur = self._conn.execute("SELECT value FROM preferences WHERE key = ?", (key,))
        row = cur.fetchone()
        return row[0] if row else default


memory = Memory()
