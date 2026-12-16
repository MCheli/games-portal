"""Liveness, and per-game status for Uptime Kuma."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models import Game, utcnow
from app.services import desired
from app.services.kube import get_kube
from app.services.views import desired_json, game_json, read_live

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    """Liveness: the process answers. Touches neither the database nor the cluster."""
    return {"status": "ok"}


@router.get("/status/{slug}")
async def game_status(slug: str, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """200 when the game is where it should be (or on its way), 503 otherwise. No sign-in:
    it is for the monitor, and says only the game's state, never who changed it."""
    game = await db.scalar(select(Game).where(Game.slug == slug))
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such game")
    now = utcnow()
    state = await desired.current_state(db, game.id)
    live = await read_live(get_kube(), game)
    view = game_json(game, state, live, now, can_manage=False)
    want = desired_json(state, now)
    body = {
        "slug": game.slug,
        "name": game.display_name,
        "healthy": view["healthy"],
        "reason": view["health_reason"],
        "desired": {"mode": want["mode"], "until": want["until"]},
        "actual": view["status"],
        "replicas": view["replicas"],
        "ready_replicas": view["ready_replicas"],
        "checked_at": now.isoformat(),
    }
    code = status.HTTP_200_OK if view["healthy"] else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=body, headers={"Cache-Control": "no-store"})
