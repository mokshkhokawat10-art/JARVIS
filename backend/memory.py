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
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS reminders ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "text TEXT NOT NULL,"
            "due_ts REAL NOT NULL,"
            "created_ts REAL NOT NULL,"
            "fired INTEGER NOT NULL DEFAULT 0,"
            "recurring TEXT)"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS notes ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "title TEXT,"
            "body TEXT NOT NULL,"
            "created_ts REAL NOT NULL,"
            "updated_ts REAL NOT NULL,"
            "tags TEXT)"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS todos ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "text TEXT NOT NULL,"
            "done INTEGER NOT NULL DEFAULT 0,"
            "created_ts REAL NOT NULL,"
            "due_ts REAL)"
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

    # ── reminders ────────────────────────────────────────
    def add_reminder(self, text: str, due_ts: float, recurring: str | None = None) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO reminders (text, due_ts, created_ts, fired, recurring) "
                "VALUES (?, ?, ?, 0, ?)",
                (text.strip(), due_ts, time.time(), recurring),
            )
            self._conn.commit()
            return cur.lastrowid

    def due_reminders(self, now: float | None = None) -> list[dict]:
        """Unfired reminders whose due time has passed — what the scheduler
        polls to decide what to fire."""
        now = time.time() if now is None else now
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, text, due_ts, recurring FROM reminders "
                "WHERE fired = 0 AND due_ts <= ? ORDER BY due_ts ASC",
                (now,),
            ).fetchall()
        return [{"id": r[0], "text": r[1], "due_ts": r[2], "recurring": r[3]} for r in rows]

    def mark_fired(self, reminder_id: int, reschedule_to: float | None = None) -> None:
        """Finalizes a one-off reminder, or pushes a recurring one's due_ts
        forward and leaves it armed for its next occurrence."""
        with self._lock:
            if reschedule_to is not None:
                self._conn.execute(
                    "UPDATE reminders SET due_ts = ? WHERE id = ?", (reschedule_to, reminder_id)
                )
            else:
                self._conn.execute("UPDATE reminders SET fired = 1 WHERE id = ?", (reminder_id,))
            self._conn.commit()

    def upcoming_reminders(self, limit: int = 10) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, text, due_ts, recurring FROM reminders "
                "WHERE fired = 0 ORDER BY due_ts ASC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{"id": r[0], "text": r[1], "due_ts": r[2], "recurring": r[3]} for r in rows]

    def cancel_reminder(self, query: str) -> int:
        """Delete unfired reminders containing any significant word of the
        query — same substring-match approach as forget(). Returns count."""
        words = [w for w in re.findall(r"[a-z0-9']+", query.lower()) if len(w) > 2]
        if not words:
            return 0
        removed = 0
        with self._lock:
            rows = self._conn.execute("SELECT id, text FROM reminders WHERE fired = 0").fetchall()
            for (rid, text) in rows:
                if any(w in text.lower() for w in words):
                    self._conn.execute("DELETE FROM reminders WHERE id = ?", (rid,))
                    removed += 1
            self._conn.commit()
        return removed

    # ── notes ────────────────────────────────────────────
    def add_note(self, body: str, title: str | None = None) -> int:
        now = time.time()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO notes (title, body, created_ts, updated_ts, tags) "
                "VALUES (?, ?, ?, ?, NULL)",
                (title, body.strip(), now, now),
            )
            self._conn.commit()
            return cur.lastrowid

    def list_notes(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, title, body, created_ts FROM notes ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{"id": r[0], "title": r[1], "body": r[2], "created_ts": r[3]} for r in rows]

    def delete_note(self, query: str) -> int:
        words = [w for w in re.findall(r"[a-z0-9']+", query.lower()) if len(w) > 2]
        if not words:
            return 0
        removed = 0
        with self._lock:
            rows = self._conn.execute("SELECT id, body FROM notes").fetchall()
            for (nid, body) in rows:
                if any(w in body.lower() for w in words):
                    self._conn.execute("DELETE FROM notes WHERE id = ?", (nid,))
                    removed += 1
            self._conn.commit()
        return removed

    # ── to-do ────────────────────────────────────────────
    def add_todo(self, text: str, due_ts: float | None = None) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO todos (text, done, created_ts, due_ts) VALUES (?, 0, ?, ?)",
                (text.strip(), time.time(), due_ts),
            )
            self._conn.commit()
            return cur.lastrowid

    def list_todos(self, include_done: bool = False, limit: int = 20) -> list[dict]:
        query = "SELECT id, text, done, due_ts FROM todos"
        if not include_done:
            query += " WHERE done = 0"
        query += " ORDER BY id ASC LIMIT ?"
        with self._lock:
            rows = self._conn.execute(query, (limit,)).fetchall()
        return [{"id": r[0], "text": r[1], "done": bool(r[2]), "due_ts": r[3]} for r in rows]

    def mark_todo_done(self, query: str) -> int:
        """Mark matching not-done todos as done by substring match. Returns count."""
        words = [w for w in re.findall(r"[a-z0-9']+", query.lower()) if len(w) > 2]
        if not words:
            return 0
        marked = 0
        with self._lock:
            rows = self._conn.execute("SELECT id, text FROM todos WHERE done = 0").fetchall()
            for (tid, text) in rows:
                if any(w in text.lower() for w in words):
                    self._conn.execute("UPDATE todos SET done = 1 WHERE id = ?", (tid,))
                    marked += 1
            self._conn.commit()
        return marked


memory = Memory()
