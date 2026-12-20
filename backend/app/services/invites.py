"""The invite message: a short, plain-text note an admin copies and sends a friend themselves.

The site doesn't email invites (Mark, Dec 20 2026: "give us a message that we can then just
send"). For one address it names every game that address can run, the site's link, that they
sign in with Google using exactly that address, and how to turn a game on. It is written in
Mark's voice, with no automated-message line: whoever sends it adds their own.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Game, GameManager, User
from app.services.access import normalize_email


def site_url() -> str:
    return settings.PUBLIC_URL.rstrip("/")


def join_names(names: list[str]) -> str:
    """ "A", "A and B", "A, B and C"."""
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def first_name(name: str | None) -> str:
    return (name or "").strip().split(" ")[0]


def message_for(email: str, game_names: list[str], name: str | None = None) -> str:
    hello = f"Hi {first_name(name)}!" if first_name(name) else "Hi!"
    games = join_names(game_names)
    them = "them" if len(game_names) > 1 else "it"
    return f"""{hello} I've set you up to run {games} on my game servers, so you can turn {them} on and off yourself.

Go to {site_url()} and sign in with Google using this exact address: {email}

To turn a game on, pick how long it should stay on (6 hours, 1 day or 3 days) and give it a few minutes. The page shows when it's ready and how to join.

Have fun!
"""


async def invite_for(db: AsyncSession, email: str) -> dict | None:
    """{email, games, text} for an address on at least one game's list; None otherwise."""
    email = normalize_email(email)
    games = list(
        await db.scalars(
            select(Game.display_name)
            .join(GameManager)
            .where(GameManager.email == email)
            .order_by(Game.display_name)
        )
    )
    if not games:
        return None
    name = await db.scalar(select(User.name).where(User.email == email))
    return {"email": email, "games": games, "text": message_for(email, games, name)}
