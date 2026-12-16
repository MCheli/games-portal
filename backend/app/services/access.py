"""Who may do what.

- A super admin (an email in GAMES_SUPER_ADMINS) sees and manages every game and the admin page.
- A manager of a game (their email is on its list) sees that game and can use all its buttons,
  "always on" included (Mark's decision, Dec 16 2026).
- Anyone else who signs in sees no games and a "ask Mark for access" page.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Game, GameManager


def normalize_email(email: str) -> str:
    return email.strip().lower()


def is_super_admin(email: str) -> bool:
    return normalize_email(email) in settings.super_admins


async def visible_games(db: AsyncSession, email: str) -> list[Game]:
    """The games this user may see and manage, by display name."""
    query = select(Game).order_by(Game.display_name)
    if not is_super_admin(email):
        query = query.join(GameManager).where(GameManager.email == normalize_email(email))
    return list(await db.scalars(query))


async def can_manage(db: AsyncSession, email: str, game: Game) -> bool:
    if is_super_admin(email):
        return True
    found = await db.scalar(
        select(GameManager.id).where(
            GameManager.game_id == game.id, GameManager.email == normalize_email(email)
        )
    )
    return found is not None
