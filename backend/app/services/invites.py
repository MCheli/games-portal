"""The invite email: tells a newly added manager they can now turn a game on and off.

Sent when an address is newly put on a game's manager list (admin managers update or game
create), and again when the admin presses "Resend invite". It goes through the same sender as
issue reports (reports.send_email: Cloudflare's Email Service REST API when its token is set,
SMTP otherwise). A failed send never fails the save: the caller records the outcome in the
audit log and shows it to the admin.

Cloudflare on the Workers Free plan only delivers to verified destination addresses in the
account; anyone else comes back as HTTP 403, code 10208 (recipient_plan_restricted), which the
admin sees as the reason.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from app.config import settings
from app.services import reports

logger = logging.getLogger("games.invites")

# Mark's rule: anything sent from his accounts starts with a line saying it is automated.
SENDER_LINE = (
    "🤖 This is an automated message from Mark's games site, built by Claude. "
    "Mark didn't type it."
)


@dataclass(frozen=True)
class InviteResult:
    email: str
    status: str  # sent | failed | not_configured
    detail: str = ""
    message_id: str = ""

    @property
    def sent(self) -> bool:
        return self.status == "sent"

    def as_json(self) -> dict:
        return {"email": self.email, "status": self.status, "detail": self.detail}


def site_url() -> str:
    return settings.PUBLIC_URL.rstrip("/")


def subject_for(game_name: str) -> str:
    return f"You can now run {game_name} on Mark's games site"


def body_for(email: str, game_name: str) -> str:
    url = site_url()
    return f"""{SENDER_LINE}

Hi! Mark added you to {game_name} on his games site, so you can now turn it on and off yourself at {url}

Sign in there with Google, using this address: {email}

When it's off, pick how long to turn it on for (6 hours, 1 day or 3 days) and give it a few minutes. The page shows when it's ready and how to join.

Have fun!
"""


def compose(email: str, game_name: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject_for(game_name)
    if settings.email_provider == "cloudflare":
        msg["From"] = formataddr((settings.CF_EMAIL_FROM_NAME, settings.CF_EMAIL_FROM))
    else:
        msg["From"] = formataddr(("Games portal", settings.SMTP_FROM or settings.SMTP_USERNAME))
    msg["To"] = email
    msg["Message-ID"] = make_msgid(domain="games.markcheli.com")
    msg.set_content(body_for(email, game_name))
    return msg


def _reason(exc: Exception) -> str:
    """A short reason that is safe to show the admin and keep in the audit log."""
    if isinstance(exc, reports.EmailSendError):
        text = str(exc)
    else:
        text = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
    return text[:300]


def deliver(email: str, game_name: str) -> InviteResult:
    """Blocking: compose and send one invite. Never raises; the result says what happened."""
    if not settings.email_provider:
        return InviteResult(email, "not_configured", "email isn't set up on the portal")
    try:
        sent = reports.send_email(compose(email, game_name))
    except Exception as exc:  # noqa: BLE001 - Cloudflare, SMTP, TLS and socket errors
        reason = _reason(exc)
        logger.error("invite to %s for %s failed: %s", email, game_name, reason)
        return InviteResult(email, "failed", reason)
    provider = getattr(sent, "provider", settings.email_provider) or "email"
    message_id = getattr(sent, "message_id", "") or ""
    detail = f"via {provider}" + (f", message_id {message_id}" if message_id else "")
    logger.info("invite to %s for %s sent %s", email, game_name, detail)
    return InviteResult(email, "sent", detail, message_id)


async def send(email: str, game_name: str) -> InviteResult:
    return await asyncio.to_thread(deliver, email, game_name)
