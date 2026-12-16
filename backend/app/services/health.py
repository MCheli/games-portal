"""Whether a game is where it should be: the rule behind /api/status/<slug> (Uptime Kuma).

Healthy (200) when the actual state matches the desired one, or while it is on its way:
- should run: running; or starting/still scaled to 0 within its start window (the game's
  typical start minutes) after it was scaled up (or, before the reconciler acted, turned on);
- should be off: off; or still stopping / not yet scaled down within GAMES_STOP_GRACE_MINUTES.
Anything else, or no reading from the cluster, is unhealthy (503).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.config import settings
from app.models import DesiredState, Game
from app.services import desired
from app.services.kube import DeploymentStatus, phase


@dataclass(frozen=True)
class Health:
    healthy: bool
    reason: str


def _within(since: datetime | None, now: datetime, minutes: float) -> bool:
    return since is not None and now - since <= timedelta(minutes=minutes)


def evaluate(
    game: Game,
    state: DesiredState | None,
    live: DeploymentStatus | None,
    now: datetime,
    stop_grace_minutes: float | None = None,
) -> Health:
    grace = settings.STOP_GRACE_MINUTES if stop_grace_minutes is None else stop_grace_minutes
    actual = phase(live)
    if actual == "unknown":
        return Health(False, "can't read the game's Deployment")
    set_at = state.set_at if state is not None else None

    if desired.wants_running(state, now):
        if actual == "running":
            return Health(True, "running, as it should be")
        window = game.typical_start_minutes
        if actual == "starting":
            since = game.last_scaled_up_at or set_at
            if _within(since, now, window):
                return Health(True, f"starting (within its {window}-minute start window)")
            return Health(False, f"turned on but not ready after {window} minutes")
        # Still scaled to 0: the reconciler hasn't acted yet.
        if _within(set_at, now, window):
            return Health(True, "turned on; waiting to be scaled up")
        return Health(False, f"should be on but is {actual}")

    if actual == "off":
        return Health(True, "off, as it should be")
    if actual == "stopping":
        if _within(game.last_scaled_down_at or set_at, now, grace):
            return Health(True, "stopping")
        return Health(False, f"still stopping after {grace} minutes")
    # running or starting while it should be off: not scaled down yet.
    if _within(set_at, now, grace):
        return Health(True, "turned off; waiting to be scaled down")
    return Health(False, f"should be off but is {actual}")
