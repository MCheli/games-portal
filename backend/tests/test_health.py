"""The /api/status rule: actual matches desired, or is on its way within the window."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.models import DesiredState, Game
from app.services import desired
from app.services.health import evaluate
from app.services.kube import DeploymentStatus, phase

NOW = datetime(2026, 12, 16, 20, 0, tzinfo=UTC)
OFF = DeploymentStatus(0, 0, 0)
STOPPING = DeploymentStatus(0, 0, 0, terminating_replicas=1)
STARTING = DeploymentStatus(1, 1, 0)
RUNNING = DeploymentStatus(1, 1, 1)


def game(start_minutes=10, up=None, down=None) -> Game:
    return Game(
        slug="ark",
        display_name="ARK",
        namespace="asa",
        deployment="asa",
        typical_start_minutes=start_minutes,
        last_scaled_up_at=up,
        last_scaled_down_at=down,
    )


def state(mode, minutes_ago=0, until_hours=6) -> DesiredState:
    until = NOW + timedelta(hours=until_hours) if mode == desired.ON_UNTIL else None
    return DesiredState(
        mode=mode, until=until, set_by="x", set_at=NOW - timedelta(minutes=minutes_ago)
    )


def test_phase():
    assert phase(None) == "unknown"
    assert phase(OFF) == "off"
    assert phase(STOPPING) == "stopping"
    assert phase(DeploymentStatus(0, 1, 1)) == "stopping"
    assert phase(STARTING) == "starting"
    assert phase(RUNNING) == "running"


def test_matches():
    assert evaluate(game(), state(desired.OFF, 600), OFF, NOW).healthy
    assert evaluate(game(), state(desired.ALWAYS_ON, 600), RUNNING, NOW).healthy
    assert evaluate(game(), state(desired.ON_UNTIL, 600), RUNNING, NOW).healthy
    assert evaluate(game(), None, OFF, NOW).healthy


def test_starting_within_the_window_is_healthy_then_not():
    g = game(start_minutes=10, up=NOW - timedelta(minutes=9))
    assert evaluate(g, state(desired.ALWAYS_ON, 9), STARTING, NOW).healthy
    g = game(start_minutes=10, up=NOW - timedelta(minutes=11))
    h = evaluate(g, state(desired.ALWAYS_ON, 11), STARTING, NOW)
    assert not h.healthy and "10 minutes" in h.reason


def test_turned_on_but_not_yet_scaled():
    assert evaluate(game(), state(desired.ALWAYS_ON, 1), OFF, NOW).healthy
    assert not evaluate(game(), state(desired.ALWAYS_ON, 30), OFF, NOW).healthy


def test_should_be_off_but_running():
    assert evaluate(game(), state(desired.OFF, 1), RUNNING, NOW).healthy  # pending
    assert not evaluate(game(), state(desired.OFF, 30), RUNNING, NOW).healthy


def test_stopping_grace():
    g = game(down=NOW - timedelta(minutes=2))
    assert evaluate(g, state(desired.OFF, 2), STOPPING, NOW, stop_grace_minutes=5).healthy
    g = game(down=NOW - timedelta(minutes=20))
    assert not evaluate(g, state(desired.OFF, 20), STOPPING, NOW, stop_grace_minutes=5).healthy


def test_no_reading_is_unhealthy():
    assert not evaluate(game(), state(desired.OFF), None, NOW).healthy


def test_an_ended_window_counts_as_off():
    s = state(desired.ON_UNTIL, 400, until_hours=-1)
    assert evaluate(game(), s, OFF, NOW).healthy
