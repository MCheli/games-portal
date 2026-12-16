"""Desired-state rules: the buttons and when a window ends (no database, no cluster)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.services import desired
from app.services.desired import ActionError, Target, plan_action

NOW = datetime(2026, 12, 16, 20, 0, tzinfo=UTC)


def on_until(hours: float) -> Target:
    return Target(desired.ON_UNTIL, NOW + timedelta(hours=hours))


@pytest.mark.parametrize("hours", [6, 24, 72, 1.5])
def test_on_for_sets_a_window(hours):
    t = plan_action(None, "on_for", hours, NOW)
    assert t == Target(desired.ON_UNTIL, NOW + timedelta(hours=hours))
    assert desired.wants_running(t, NOW)


def test_on_for_needs_hours_in_range():
    with pytest.raises(ActionError):
        plan_action(None, "on_for", None, NOW)
    with pytest.raises(ActionError):
        plan_action(None, "on_for", 0, NOW)
    with pytest.raises(ActionError):
        plan_action(None, "on_for", 24 * 31, NOW)


def test_extend_adds_to_the_end_of_the_window():
    t = plan_action(on_until(2), "extend", 6, NOW)
    assert t.until == NOW + timedelta(hours=8)


def test_extend_refuses_off_and_always_on():
    with pytest.raises(ActionError):
        plan_action(Target(desired.OFF), "extend", 6, NOW)
    with pytest.raises(ActionError):
        plan_action(Target(desired.ALWAYS_ON), "extend", 6, NOW)
    with pytest.raises(ActionError):  # a window that already ended
        plan_action(on_until(-1), "extend", 6, NOW)


def test_off_after_turns_always_on_into_a_window():
    t = plan_action(Target(desired.ALWAYS_ON), "off_after", 3, NOW)
    assert t == Target(desired.ON_UNTIL, NOW + timedelta(hours=3))


def test_off_after_can_shorten_a_window():
    t = plan_action(on_until(48), "off_after", 1, NOW)
    assert t.until == NOW + timedelta(hours=1)


def test_off_after_refuses_a_game_that_is_off():
    with pytest.raises(ActionError):
        plan_action(None, "off_after", 3, NOW)


def test_always_on_and_off_now():
    assert plan_action(None, "always_on", None, NOW) == Target(desired.ALWAYS_ON)
    assert plan_action(on_until(5), "off_now", None, NOW) == Target(desired.OFF)


def test_unknown_action():
    with pytest.raises(ActionError):
        plan_action(None, "reboot", None, NOW)


def test_expiry():
    assert desired.is_expired(on_until(-0.01), NOW)
    assert desired.is_expired(on_until(0), NOW)  # ends exactly now
    assert not desired.is_expired(on_until(1), NOW)
    assert not desired.is_expired(Target(desired.ALWAYS_ON), NOW)
    assert not desired.wants_running(on_until(0), NOW)


def test_unknown_or_missing_mode_means_off():
    assert not desired.wants_running(None, NOW)
    assert not desired.wants_running(Target("schedule"), NOW)


def test_describe():
    assert desired.describe(None) == "off"
    assert desired.describe(Target(desired.ALWAYS_ON)) == "always on"
    assert desired.describe(on_until(1)) == "on until 2026-12-16 21:00 UTC"
