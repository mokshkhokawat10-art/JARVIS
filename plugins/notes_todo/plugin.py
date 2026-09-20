"""Notes and to-do list plugin.

"add a note that X", "show my notes", "add a todo to X",
"what's on my to-do list", "mark X done". Kept separate from the
reminders plugin since it has no scheduling dependency.
"""
import re

from backend.memory import memory

NAME = "notes_todo"
PATTERNS = [
    r"^add (?:a )?note(?: that| saying)? (.+)$",
    r"^(?:show|list) (?:my )?notes\??$",
    r"^add (?:a )?(?:to-?do|task)(?: that| to)? (.+)$",
    r"^(?:what'?s on |show |list )(?:my )?to-?do(?: list)?\??$",
    r"^(?:mark (.+) (?:as )?done|(?:complete|finish) (.+))$",
]


def _list_notes():
    items = memory.list_notes(limit=8)
    if not items:
        return "You have no notes yet."
    return "Your notes: " + "; ".join(n["body"] for n in items) + "."


def _list_todos():
    items = memory.list_todos(limit=10)
    if not items:
        return "Your to-do list is empty."
    return "Your to-do list: " + "; ".join(t["text"] for t in items) + "."


def _mark_done(query):
    n = memory.mark_todo_done(query)
    if n == 0:
        return "I couldn't find a matching to-do to mark done."
    return f"Marked {n} item{'s' if n != 1 else ''} done."


def handle(match, text):
    low = text.lower().strip()

    m = re.match(r"^add (?:a )?note(?: that| saying)? (.+)$", low)
    if m:
        memory.add_note(m.group(1).strip())
        return "Noted."

    if re.match(r"^(?:show|list) (?:my )?notes\??$", low):
        return _list_notes()

    m = re.match(r"^add (?:a )?(?:to-?do|task)(?: that| to)? (.+)$", low)
    if m:
        task = m.group(1).strip()
        memory.add_todo(task)
        return f"Added to your to-do list: {task}."

    if re.match(r"^(?:what'?s on |show |list )(?:my )?to-?do(?: list)?\??$", low):
        return _list_todos()

    m = re.match(r"^mark (.+) (?:as )?done$", low) or re.match(r"^(?:complete|finish) (.+)$", low)
    if m:
        return _mark_done(m.group(1))

    return None
