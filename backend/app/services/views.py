"""The JSON shape of a game for the UI and /api/status, with its live Deployment reading."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime

from app.models import DesiredState, Game
from app.services import desired
from app.services.health import evaluate
from app.services.kube import DeploymentStatus, KubeClient, KubeError, phase

logger = logging.getLogger("games.views")
_PLACEHOLDER = re.compile(r"\{(address|host|port)\}")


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


def split_address(address: str) -> tuple[str, str]:
    """("minecraft.example.com", "25565") from "minecraft.example.com:25565"; no port -> ""."""
    address = address.strip()
    host, sep, port = address.rpartition(":")
    if sep and host and port.isdigit() and "]" not in port:
        return host, port
    return address, ""


def join_json(game: Game) -> dict:
    """The join panel: the address, its host and port, and the steps with those filled in.

    Plain text only: the UI escapes it like any other text. Unknown {placeholders} stay as typed.
    """
    address = (game.connect_info or "").strip()
    host, port = split_address(address)
    values = {"address": address, "host": host, "port": port}
    steps = []
    for line in (game.join_steps or "").splitlines():
        line = line.strip()
        if line:
            steps.append(_PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), line))
    return {"address": address, "host": host, "port": port, "steps": steps}


def game_json(
    game: Game,
    state: DesiredState | None,
    live: DeploymentStatus | None,
    now: datetime,
    *,
    can_manage: bool,
    people: list[dict] | None = None,
) -> dict:
    """people: the game's managers, for super admins only (None leaves the key out)."""
    health = evaluate(game, state, live, now)
    return {
        "slug": game.slug,
        "display_name": game.display_name,
        "connect_info": game.connect_info,
        "join": join_json(game) if can_manage else None,
        "typical_start_minutes": game.typical_start_minutes,
        # When the reconciler last scaled it up: how long a start has been going.
        "started_at": game.last_scaled_up_at.isoformat() if game.last_scaled_up_at else None,
        "desired": desired_json(state, now),
        "status": phase(live),
        "replicas": None if live is None else live.replicas,
        "ready_replicas": None if live is None else live.ready_replicas,
        "healthy": health.healthy,
        "health_reason": health.reason,
        "can_manage": can_manage,
    } | ({"people": people} if people is not None else {})
