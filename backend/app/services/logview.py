"""Builds the log panel's response for one game: phase, filtered lines, and a little pod info.

Reads the cluster (in a thread, like app.services.views) and keeps two small in-memory maps:
a few-second cache per game, so several friends watching the same boot cost one log read,
and which pod has already logged its "ready" line (that line scrolls out of the tail).
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime

from app.models import DesiredState, Game
from app.services import desired, gamelog
from app.services.kube import KubeClient, KubeError, PodInfo, phase

logger = logging.getLogger("games.logs")

CACHE_SECONDS = 3.0
_cache: dict[str, tuple[float, dict]] = {}
_ready_pods: dict[str, str] = {}


def reset() -> None:
    _cache.clear()
    _ready_pods.clear()


def _pick(pods: list[PodInfo]) -> PodInfo | None:
    live = [p for p in pods if not p.deleting]
    return (live or pods or [None])[0]


async def build(kube: KubeClient, game: Game, state: DesiredState | None, now: datetime) -> dict:
    hit = _cache.get(game.slug)
    if hit is not None and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]

    note = None
    lines: list[str] = []
    pod: PodInfo | None = None
    marker = None
    try:
        live = await asyncio.to_thread(kube.get_deployment, game.namespace, game.deployment)
    except KubeError as exc:
        logger.warning("%s: can't read the Deployment: %s", game.slug, exc)
        live = None
    dep_phase = phase(live)

    if live is not None and (live.replicas or live.spec_replicas or live.terminating_replicas):
        try:
            pods = await asyncio.to_thread(kube.list_pods, game.namespace, dict(live.selector))
            pod = _pick(pods)
        except KubeError as exc:
            logger.warning("%s: can't list pods: %s", game.slug, exc)
            note = "The portal can't see this server's log yet."
        if pod is not None and pod.waiting_reason not in ("ContainerCreating", "PodInitializing"):
            try:
                raw = await asyncio.to_thread(
                    kube.read_log, game.namespace, pod.name, pod.container
                )
                lines = gamelog.filter_lines(raw)
                marker = gamelog.log_marker(raw)
            except KubeError as exc:
                logger.warning("%s: can't read the log: %s", game.slug, exc)
                note = "The portal can't read this server's log right now."

    if pod is not None and marker == gamelog.READY:
        _ready_pods[game.slug] = pod.name
    ready_seen = pod is not None and _ready_pods.get(game.slug) == pod.name

    ph = gamelog.game_phase(
        deployment_phase=dep_phase,
        wants_running=desired.wants_running(state, now),
        pod=pod,
        marker=marker,
        ready_seen=ready_seen,
        typical_start_minutes=game.typical_start_minutes,
        now=now,
    )
    body = {
        "slug": game.slug,
        "phase": {"key": ph.key, "label": ph.label, "detail": ph.detail},
        "lines": lines,
        "note": note,
        "pod": (
            {
                "started_at": pod.started_at.isoformat() if pod.started_at else None,
                "restarts": pod.restarts,
            }
            if pod is not None
            else None
        ),
        "fetched_at": now.isoformat(),
    }
    _cache[game.slug] = (time.monotonic(), body)
    return body
