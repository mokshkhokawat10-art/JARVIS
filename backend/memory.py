"""Long-term memory: SQLite-backed conversation history + remembered facts."""
import re
import sqlite3
import threading
import time
from pathlib import Path

from config.settings import settings

_DB_PATH: Path = settings.memory_dir / "jarvis.db"


class Memory:
    def __init__(self, db_path: Path = _DB_PATH):
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS messages ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "role TEXT NOT NULL,"
            "content TEXT NOT NULL,"
            "ts REAL NOT NULL)"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS facts ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "content TEXT NOT NULL,"
            "ts REAL NOT NULL)"
        )
        self._conn.commit()

    # ── conversation history ─────────────────────────────
    def add_message(self, role: str, content: str) -> None:
        content = (content or "").strip()
        if not content:
            return
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages (role, content, ts) VALUES (?, ?, ?)",
                (role, content, time.time()),
            )
            self._conn.commit()

    def recent_messages(self, turns: int | None = None) -> list[dict]:
        """Last N user/assistant messages, oldest first, ready for the API."""
        limit = (turns or settings.context_turns) * 2
        with self._lock:
            rows = self._conn.execute(
                "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        rows.reverse()
        # The API requires alternating roles starting with 'user'; trim leading assistant rows.
        while rows and rows[0][0] != "user":
            rows.pop(0)
        return [{"role": r, "content": c} for r, c in rows]

    # ── facts ────────────────────────────────────────────
    def add_fact(self, content: str) -> None:
        content = content.strip().rstrip(".") + "."
        with self._lock:
            self._conn.execute(
                "INSERT INTO facts (content, ts) VALUES (?, ?)", (content, time.time())
            )
            self._conn.commit()

    def all_facts(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT content FROM facts ORDER BY id ASC"
            ).fetchall()
        return [r[0] for r in rows]

    def facts_text(self, limit: int = 25) -> str:
        facts = self.all_facts()[-limit:]
        return "\n".join(f"- {f}" for f in facts)

    def forget(self, query: str) -> int:
        """Delete facts containing any significant word of the query. Returns count."""
        words = [w for w in re.findall(r"[a-z0-9']+", query.lower()) if len(w) > 2]
        if not words:
            return 0
        removed = 0
        with self._lock:
            for (fid, content) in self._conn.execute("SELECT id, content FROM facts").fetchall():
                low = content.lower()
                if any(w in low for w in words):
                    self._conn.execute("DELETE FROM facts WHERE id = ?", (fid,))
                    removed += 1
            self._conn.commit()
        return removed

    def search_facts(self, query: str) -> list[str]:
        words = [w for w in re.findall(r"[a-z0-9']+", query.lower()) if len(w) > 2]
        hits = []
        for fact in self.all_facts():
            low = fact.lower()
            score = sum(1 for w in words if w in low)
            if score:
                hits.append((score, fact))
        hits.sort(key=lambda x: -x[0])
        return [f for _, f in hits]

    def relevant_facts_text(self, query: str, limit: int = 15) -> str:
        """Facts to inject into the brain's prompt for this specific message.
        Prefers facts relevant to the query (via search_facts) over the
        unranked last-N facts_text() used, so a long-running user doesn't
        lose older facts just because newer ones pushed them out of the
        window. Falls back to the most recent facts when nothing matches
        (e.g. small talk with no keyword overlap), so general conversation
        still gets some personalization."""
        hits = self.search_facts(query)[:limit]
        facts = hits if hits else self.all_facts()[-limit:]
        return "\n".join(f"- {f}" for f in facts)


memory = Memory()
