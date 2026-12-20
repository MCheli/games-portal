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
from app.models import Game, GameManager, User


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


async def people_by_game(db: AsyncSession, game_ids: list[int]) -> dict[int, list[dict]]:
    """For super admins: each game's manager emails, with when each last signed in (None: not
    yet). Sorted by email."""
    if not game_ids:
        return {}
    rows = await db.execute(
        select(GameManager.game_id, GameManager.email, User.last_login_at)
        .outerjoin(User, User.email == GameManager.email)
        .where(GameManager.game_id.in_(game_ids))
        .order_by(GameManager.email)
    )
    people: dict[int, list[dict]] = {gid: [] for gid in game_ids}
    for game_id, email, last_login_at in rows:
        people[game_id].append(
            {
                "email": email,
                "last_login_at": last_login_at.isoformat() if last_login_at else None,
            }
        )
    return people


async def names_for(db: AsyncSession, emails: list[str | None]) -> dict[str, str | None]:
    """The Google display name stored for each of these addresses (lowercased keys)."""
    wanted = {normalize_email(e) for e in emails if e and "@" in e}
    if not wanted:
        return {}
    rows = await db.execute(select(User.email, User.name).where(User.email.in_(wanted)))
    return {email.lower(): name for email, name in rows}
