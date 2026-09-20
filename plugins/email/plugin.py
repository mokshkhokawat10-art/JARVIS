"""Email plugin — Gmail (or any IMAP/SMTP provider) via an app password.

Reads ("check my email", "read my latest email") work whenever email is
configured. Sending is compose-then-confirm: "email x@y.com saying ..."
drafts a message and reads it back; nothing sends until an explicit
"send it" / "send the email" follow-up, and even then only if
EMAIL_ALLOW_SEND=true. Deliberately does NOT accept a bare "yes" as
confirmation — that word is too generic and could get said in an
unrelated reply, which would risk sending a stale draft by accident.
"""
import re

from backend import email_client
from config.settings import settings

NAME = "email"
PATTERNS = [
    r"^(?:check|any new) (?:my )?emails?\??$",
    r"^(?:read|show) (?:me )?my (?:latest|last|newest) email\??$",
    r"^email (\S+@\S+) (?:saying|that says|with the message) (.+)$",
    r"^send (?:it|the email)$",
    r"^(?:cancel|discard) (?:the )?(?:draft|email)$",
]


def _not_configured():
    return "Email isn't configured yet — set EMAIL_ADDRESS and EMAIL_APP_PASSWORD in the dot env file."


def _check_email():
    if not email_client.configured():
        return _not_configured()
    try:
        summary = email_client.unread_summary(limit=5)
    except Exception as exc:
        return f"I couldn't check your email: {exc}"
    if summary["count"] == 0:
        return "No new emails."
    lines = "; ".join(f"{i['from']}: {i['subject']}" for i in summary["items"])
    return f"You have {summary['count']} unread email{'s' if summary['count'] != 1 else ''}. Latest: {lines}."


def _latest_email():
    if not email_client.configured():
        return _not_configured()
    try:
        item = email_client.latest_email()
    except Exception as exc:
        return f"I couldn't read your email: {exc}"
    if item is None:
        return "Your inbox is empty."
    return f"Latest email from {item['from']}, subject {item['subject']}: {item['snippet']}"


def _start_draft(to, body):
    if not email_client.configured():
        return _not_configured()
    draft = email_client.draft_email(to, body)
    return (f'Drafted an email to {draft["to"]}: "{draft["body"]}". '
            f'Say "send it" to send, or "cancel the email" to discard.')


def _confirm_send():
    draft = email_client.pending_draft()
    if draft is None:
        return "There's no draft waiting to be sent."
    if not settings.email_allow_send:
        return ("Sending email is locked, as a safety measure. "
                "Set EMAIL underscore ALLOW underscore SEND to true in the dot env file to enable it.")
    try:
        to = email_client.send_pending()
    except TimeoutError:
        return "That draft expired — dictate the email again."
    except Exception as exc:
        return f"I couldn't send that: {exc}"
    return f"Sent to {to}."


def _cancel_draft():
    if email_client.pending_draft() is None:
        return "There's no draft to discard."
    email_client.discard_draft()
    return "Discarded the draft."


def handle(match, text):
    low = text.lower().strip()

    if re.match(r"^(?:check|any new) (?:my )?emails?\??$", low):
        return _check_email()

    if re.match(r"^(?:read|show) (?:me )?my (?:latest|last|newest) email\??$", low):
        return _latest_email()

    m = re.match(r"^email (\S+@\S+) (?:saying|that says|with the message) (.+)$", text, re.I)
    if m:
        return _start_draft(m.group(1), m.group(2).strip())

    if re.match(r"^send (?:it|the email)$", low):
        return _confirm_send()

    if re.match(r"^(?:cancel|discard) (?:the )?(?:draft|email)$", low):
        return _cancel_draft()

    return None
