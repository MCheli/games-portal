"""Desired state: what each game should be doing, and the actions that change it.

Pure rules (no database, no cluster) plus two small helpers that read and write the
desired_states history. See app.models for why a mode is a plain string.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, DesiredState, Game, utcnow

OFF = "off"
ON_UNTIL = "on_until"
ALWAYS_ON = "always_on"
MODES = frozenset({OFF, ON_UNTIL, ALWAYS_ON})

ACTIONS = frozenset({"on_for", "extend", "always_on", "off_after", "off_now"})
HOURS_ACTIONS = frozenset({"on_for", "extend", "off_after"})
# Custom durations: at least 15 minutes, at most 30 days.
MIN_HOURS = 0.25
MAX_HOURS = 24 * 30


class ActionError(ValueError):
    """An action that doesn't apply to the game's current state (answered with 409/422)."""


@dataclass(frozen=True)
class Target:
    mode: str
    until: datetime | None = None


def wants_running(state: DesiredState | Target | None, now: datetime) -> bool:
    """Whether the game should have a replica now. No state, or an unknown mode, means off."""
    if state is None:
        return False
    if state.mode == ALWAYS_ON:
        return True
    if state.mode == ON_UNTIL:
        return state.until is not None and state.until > now
    return False


def is_expired(state: DesiredState | None, now: datetime) -> bool:
    return (
        state is not None and state.mode == ON_UNTIL and (state.until is None or state.until <= now)
    )


def describe(state: DesiredState | Target | None) -> str:
    """A short text for the audit log."""
    if state is None or state.mode == OFF:
        return "off"
    if state.mode == ALWAYS_ON:
        return "always on"
    if state.mode == ON_UNTIL and state.until is not None:
        return f"on until {state.until.astimezone(UTC).strftime('%Y-%m-%d %H:%M UTC')}"
    return state.mode


def plan_action(
    current: DesiredState | None, action: str, hours: float | None, now: datetime
) -> Target:
    """The new desired state for `action`, or ActionError if it doesn't apply now."""
    if action not in ACTIONS:
        raise ActionError(f"Unknown action {action!r}.")
    if action in HOURS_ACTIONS:
        if hours is None:
            raise ActionError("This action needs a number of hours.")
        if not (MIN_HOURS <= hours <= MAX_HOURS):
            raise ActionError(f"Hours must be between {MIN_HOURS} and {MAX_HOURS}.")
        delta = timedelta(hours=hours)
    running = wants_running(current, now)

    if action == "on_for":
        return Target(ON_UNTIL, now + delta)
    if action == "extend":
        if current is None or current.mode != ON_UNTIL or not running:
            raise ActionError("Only a game that is on for a set time can be extended.")
        return Target(ON_UNTIL, max(current.until, now) + delta)
    if action == "off_after":
        if not running:
            raise ActionError("The game is off; turn it on first.")
        return Target(ON_UNTIL, now + delta)
    if action == "always_on":
        return Target(ALWAYS_ON)
    # off_now
    return Target(OFF)


async def current_state(db: AsyncSession, game_id: int) -> DesiredState | None:
    return await db.scalar(
        select(DesiredState)
        .where(DesiredState.game_id == game_id)
        .order_by(DesiredState.id.desc())
        .limit(1)
    )


async def current_states(db: AsyncSession) -> dict[int, DesiredState]:
    """Every game's newest desired state, by game id."""
    latest = select(func.max(DesiredState.id).label("id")).group_by(DesiredState.game_id).subquery()
    rows = await db.scalars(select(DesiredState).join(latest, DesiredState.id == latest.c.id))
    return {row.game_id: row for row in rows}


async def set_state(
    db: AsyncSession,
    game: Game,
    target: Target,
    actor: str,
    action: str,
    previous: DesiredState | None,
    now: datetime | None = None,
    detail: str | None = None,
) -> DesiredState:
    """Record a new desired state and its audit entry (the caller commits)."""
    row = DesiredState(
        game_id=game.id,
        mode=target.mode,
        until=target.until,
        set_by=actor,
        set_at=now or utcnow(),
    )
    db.add(row)
    db.add(
        AuditLog(
            at=row.set_at,
            actor=actor,
            game_slug=game.slug,
            action=action,
            from_value=describe(previous),
            to_value=describe(target),
            detail=detail,
        )
    )
    await db.flush()
    return row
