"""Games for the signed-in user, and the buttons (actions) that change a game's desired state."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import Game, User, utcnow
from app.services import desired, reconciler
from app.services.access import can_manage, is_super_admin, visible_games
from app.services.kube import get_kube
from app.services.views import game_json, read_live, read_live_many

router = APIRouter()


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
    return [
        game_json(g, states.get(g.id), live, now, can_manage=True)
        for g, live in zip(games, lives, strict=True)
    ]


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
    return game_json(game, state, live, utcnow(), can_manage=True)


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
    return game_json(game, state, live, now, can_manage=True)
