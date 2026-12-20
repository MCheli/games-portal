"""Games for the signed-in user, and the buttons (actions) that change a game's desired state."""

from __future__ import annotations

import math
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ratelimit import RateLimiter
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import Game, User, utcnow
from app.services import desired, logview, reconciler
from app.services.access import (
    can_manage,
    is_super_admin,
    names_for,
    people_by_game,
    visible_games,
)
from app.services.kube import get_kube
from app.services.views import game_json, read_live, read_live_many

router = APIRouter()

# The log panel polls every few seconds while open; two cards open is ~30 a minute.
LOG_LIMIT_PER_USER = RateLimiter(limit=60, window_seconds=60)
LOG_LIMIT_GLOBAL = RateLimiter(limit=300, window_seconds=60)


def _limit(limiter: RateLimiter, key: str, what: str) -> None:
    wait = limiter.hit(key)
    if wait is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many {what}; try again in a moment.",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )


class ActionIn(BaseModel):
    action: Literal["on_for", "extend", "always_on", "off_after", "off_now"]
    hours: float | None = Field(default=None, ge=desired.MIN_HOURS, le=desired.MAX_HOURS)


@router.get("/me")
async def me(user: User = Depends(get_current_user)) -> dict:
    return {
        "email": user.email,
        "name": user.name,
        "is_super_admin": is_super_admin(user.email),
    }


@router.get("/games")
async def list_games(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[dict]:
    games = await visible_games(db, user.email)
    states = await desired.current_states(db)
    lives = await read_live_many(get_kube(), games)
    now = utcnow()
    # Only super admins see who else can run each game (and change it, on the card).
    admin = is_super_admin(user.email)
    people = await people_by_game(db, [g.id for g in games]) if admin else {}
    names = await names_for(db, [s.set_by for s in states.values() if s is not None])
    return [
        game_json(
            g,
            states.get(g.id),
            live,
            now,
            can_manage=True,
            people=people.get(g.id),
            **_viewer(user, names),
        )
        for g, live in zip(games, lives, strict=True)
    ]


def _viewer(user: User, names: dict[str, str | None]) -> dict:
    """Who is looking, for how much of "who changed it" they may see (views.desired_json)."""
    return {"viewer": user.email, "viewer_is_admin": is_super_admin(user.email), "names": names}


async def _managed_game(db: AsyncSession, user: User, slug: str) -> Game:
    game = await db.scalar(select(Game).where(Game.slug == slug))
    # Same answer for a game that doesn't exist and one the user can't see.
    if game is None or not await can_manage(db, user.email, game):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such game")
    return game


@router.get("/games/{slug}")
async def get_game(
    slug: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    game = await _managed_game(db, user, slug)
    state = await desired.current_state(db, game.id)
    live = await read_live(get_kube(), game)
    people = await people_by_game(db, [game.id]) if is_super_admin(user.email) else {}
    names = await names_for(db, [state.set_by if state else None])
    return game_json(
        game,
        state,
        live,
        utcnow(),
        can_manage=True,
        people=people.get(game.id),
        **_viewer(user, names),
    )


@router.post("/games/{slug}/actions")
async def act(
    slug: str,
    payload: ActionIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    game = await _managed_game(db, user, slug)
    now = utcnow()
    current = await desired.current_state(db, game.id)
    try:
        target = desired.plan_action(current, payload.action, payload.hours, now)
    except desired.ActionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    state = await desired.set_state(
        db,
        game,
        target,
        actor=user.email,
        action=payload.action,
        previous=current,
        now=now,
        detail=f"{payload.hours:g} h" if payload.action in desired.HOURS_ACTIONS else None,
    )
    # Commit before waking the reconciler, so its pass sees the new state.
    await db.commit()
    reconciler.kick()
    live = await read_live(get_kube(), game)
    names = await names_for(db, [state.set_by])
    return game_json(game, state, live, now, can_manage=True, **_viewer(user, names))


@router.get("/games/{slug}/logs")
async def game_logs(
    slug: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> JSONResponse:
    """The game's phase in plain words and the last ~100 filtered lines of its server log.

    Managers of the game and super admins only. Lines are filtered and redacted on the server
    (app.services.gamelog); the UI shows them as plain text.
    """
    game = await _managed_game(db, user, slug)
    _limit(LOG_LIMIT_PER_USER, user.email, "log requests")
    _limit(LOG_LIMIT_GLOBAL, "*", "log requests")
    state = await desired.current_state(db, game.id)
    body = await logview.build(get_kube(), game, state, utcnow())
    return JSONResponse(body, headers={"Cache-Control": "no-store"})
