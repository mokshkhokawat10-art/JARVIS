"""Email — Gmail (or any IMAP/SMTP provider) via an app password.

Stdlib only (imaplib/smtplib/email) — no new dependency. Reads (unread
count, latest email) work whenever credentials are configured. Sending
is compose-then-confirm: draft_email() stages a message and returns it
for JARVIS to read back; nothing reaches SMTP until send_pending() is
called explicitly, and even then only if settings.email_allow_send is
true. A module-level "one pending draft at a time" variable is a
deliberate, appropriately-scoped simplification for a single-user app —
not a pattern to generalize if this ever became multi-user.

Credentials (EMAIL_APP_PASSWORD) are read from settings and used only to
authenticate to IMAP/SMTP — never logged, never echoed back in a reply.
"""
import imaplib
import logging
import smtplib
import time
from email import message_from_bytes
from email.header import decode_header
from email.mime.text import MIMEText

from config.settings import settings

logger = logging.getLogger(__name__)

_DRAFT_TTL = 300  # seconds — an old draft shouldn't be sendable much later
_pending_draft: dict | None = None


def configured() -> bool:
    return bool(settings.email_address and settings.email_app_password)


def _connect_imap() -> imaplib.IMAP4_SSL:
    conn = imaplib.IMAP4_SSL(settings.email_imap_host)
    conn.login(settings.email_address, settings.email_app_password)
    conn.select("INBOX")
    return conn


def _decode(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    out = []
    for text, enc in parts:
        if isinstance(text, bytes):
            out.append(text.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(text)
    return "".join(out)


def _extract_text(msg) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get("Content-Disposition"):
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        return ""
    payload = msg.get_payload(decode=True)
    if not payload:
        return ""
    return payload.decode(msg.get_content_charset() or "utf-8", errors="replace")


def unread_summary(limit: int = 5) -> dict:
    """Non-destructive: uses BODY.PEEK so unread mail stays unread."""
    conn = _connect_imap()
    try:
        _, data = conn.search(None, "UNSEEN")
        ids = data[0].split() if data and data[0] else []
        items = []
        for msg_id in reversed(ids[-limit:]):
            _, msg_data = conn.fetch(msg_id, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")
            if not msg_data or not msg_data[0]:
                continue
            msg = message_from_bytes(msg_data[0][1])
            items.append({
                "from": _decode(msg.get("From", "")),
                "subject": _decode(msg.get("Subject")) or "(no subject)",
            })
        return {"count": len(ids), "items": items}
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def latest_email() -> dict | None:
    conn = _connect_imap()
    try:
        _, data = conn.search(None, "ALL")
        ids = data[0].split() if data and data[0] else []
        if not ids:
            return None
        _, msg_data = conn.fetch(ids[-1], "(BODY.PEEK[])")
        if not msg_data or not msg_data[0]:
            return None
        msg = message_from_bytes(msg_data[0][1])
        return {
            "from": _decode(msg.get("From", "")),
            "subject": _decode(msg.get("Subject")) or "(no subject)",
            "snippet": _extract_text(msg)[:300].strip(),
        }
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def draft_email(to: str, body: str, subject: str | None = None) -> dict:
    global _pending_draft
    _pending_draft = {
        "to": to.strip(),
        "subject": (subject or "Message from JARVIS").strip(),
        "body": body.strip(),
        "created_ts": time.time(),
    }
    return _pending_draft


def pending_draft() -> dict | None:
    return _pending_draft


def discard_draft() -> None:
    global _pending_draft
    _pending_draft = None


def send_pending() -> str:
    """Returns the recipient on success. Raises ValueError (no draft),
    TimeoutError (draft expired), or PermissionError (sending disabled)."""
    global _pending_draft
    draft = _pending_draft
    if draft is None:
        raise ValueError("No pending draft to send.")
    if time.time() - draft["created_ts"] > _DRAFT_TTL:
        _pending_draft = None
        raise TimeoutError("Draft expired.")
    if not settings.email_allow_send:
        raise PermissionError("Sending is disabled (EMAIL_ALLOW_SEND=false).")

    msg = MIMEText(draft["body"])
    msg["Subject"] = draft["subject"]
    msg["From"] = settings.email_address
    msg["To"] = draft["to"]
    with smtplib.SMTP_SSL(settings.email_smtp_host, 465) as smtp:
        smtp.login(settings.email_address, settings.email_app_password)
        smtp.send_message(msg)

    _pending_draft = None
    return draft["to"]
