"""The JSON shape of a game for the UI and /api/status, with its live Deployment reading."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from app.models import DesiredState, Game
from app.services import desired
from app.services.health import evaluate
from app.services.kube import DeploymentStatus, KubeClient, KubeError, phase

logger = logging.getLogger("games.views")


async def read_live(kube: KubeClient, game: Game) -> DeploymentStatus | None:
    try:
        return await asyncio.to_thread(kube.get_deployment, game.namespace, game.deployment)
    except KubeError as exc:
        logger.warning("%s: can't read the Deployment: %s", game.slug, exc)
        return None


async def read_live_many(kube: KubeClient, games: list[Game]) -> list[DeploymentStatus | None]:
    return list(await asyncio.gather(*(read_live(kube, g) for g in games)))


def desired_json(state: DesiredState | None, now: datetime) -> dict:
    mode = state.mode if state is not None else desired.OFF
    until = state.until if state is not None and mode == desired.ON_UNTIL else None
    seconds_left = None
    if until is not None:
        seconds_left = max(0, int((until - now).total_seconds()))
    return {
        "mode": mode,
        "until": until.isoformat() if until else None,
        "seconds_left": seconds_left,
        "set_by": state.set_by if state is not None else None,
        "set_at": state.set_at.isoformat() if state is not None else None,
        "wants_running": desired.wants_running(state, now),
    }


def game_json(
    game: Game,
    state: DesiredState | None,
    live: DeploymentStatus | None,
    now: datetime,
    *,
    can_manage: bool,
) -> dict:
    health = evaluate(game, state, live, now)
    return {
        "slug": game.slug,
        "display_name": game.display_name,
        "connect_info": game.connect_info,
        "typical_start_minutes": game.typical_start_minutes,
        "desired": desired_json(state, now),
        "status": phase(live),
        "replicas": None if live is None else live.replicas,
        "ready_replicas": None if live is None else live.ready_replicas,
        "healthy": health.healthy,
        "health_reason": health.reason,
        "can_manage": can_manage,
    }
