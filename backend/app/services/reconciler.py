"""The reconciler: make every game's Deployment match its desired state.

One pass (reconcile_once):
1. An on_until window that has ended becomes "off" (a new desired-state row, audited).
2. The Deployment's scale is read; if it isn't 1 for a game that should run, or 0 for one that
   shouldn't, it is patched and the change audited.

It is idempotent (a game already at its target is left alone) and keeps no state of its own:
everything is in Postgres, so a restart picks up where it left off and a timer that ran out
while the portal was down is enforced on the first pass. A Postgres advisory lock makes sure
only one pass runs at a time across processes and replicas.

The loop (Reconciler) runs a pass every GAMES_RECONCILE_INTERVAL_SECONDS and right away when
kick() is called after a change.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, Game, utcnow
from app.services import desired
from app.services.kube import KubeClient, KubeError

logger = logging.getLogger("games.reconciler")

# pg_try_advisory_xact_lock key: "games-reconcile" as a stable 64-bit number.
ADVISORY_LOCK_KEY = 0x67616D65735F7263
SYSTEM_ACTOR = "system"


@dataclass
class GameResult:
    slug: str
    target: int
    observed: int | None = None
    changed: bool = False
    expired: bool = False
    error: str | None = None


# Dry-run and failure notes already audited, per game, so a pass that can't (or mustn't) act
# doesn't add the same audit entry every minute. Cleared once the game is at its target.
_noted: dict[str, tuple[str, int, int]] = {}


async def reconcile_once(
    db: AsyncSession,
    kube: KubeClient,
    now: datetime | None = None,
    dry_run: bool = False,
) -> list[GameResult] | None:
    """One pass over every game. Returns None if another pass holds the lock. Caller commits."""
    got_lock = await db.scalar(
        text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": ADVISORY_LOCK_KEY}
    )
    if not got_lock:
        logger.info("another reconcile pass is running; skipping this one")
        return None

    now = now or utcnow()
    games = list(await db.scalars(select(Game).order_by(Game.slug)))
    states = await desired.current_states(db)
    results: list[GameResult] = []

    for game in games:
        state = states.get(game.id)
        expired = False
        if desired.is_expired(state, now):
            state = await desired.set_state(
                db,
                game,
                desired.Target(desired.OFF),
                actor=SYSTEM_ACTOR,
                action="timer_ended",
                previous=state,
                now=now,
            )
            expired = True
        target = 1 if desired.wants_running(state, now) else 0
        result = GameResult(slug=game.slug, target=target, expired=expired)
        results.append(result)

        try:
            observed = await asyncio.to_thread(kube.get_scale, game.namespace, game.deployment)
        except KubeError as exc:
            result.error = str(exc)
            logger.warning("%s: can't read the scale: %s", game.slug, exc)
            continue
        result.observed = observed
        if observed == target:
            _noted.pop(game.slug, None)
            continue

        if dry_run:
            if _noted.get(game.slug) != ("dry_run", observed, target):
                _noted[game.slug] = ("dry_run", observed, target)
                db.add(_scale_audit(game, observed, target, now, "dry run: not scaled"))
            logger.info("%s: would scale %s -> %s (dry run)", game.slug, observed, target)
            continue

        try:
            await asyncio.to_thread(kube.set_scale, game.namespace, game.deployment, target)
        except KubeError as exc:
            result.error = str(exc)
            logger.error("%s: scaling %s -> %s failed: %s", game.slug, observed, target, exc)
            if _noted.get(game.slug) != ("failed", observed, target):
                _noted[game.slug] = ("failed", observed, target)
                db.add(_scale_audit(game, observed, target, now, f"failed: {exc}"))
            continue
        result.changed = True
        _noted.pop(game.slug, None)
        if target:
            game.last_scaled_up_at = now
        else:
            game.last_scaled_down_at = now
        db.add(_scale_audit(game, observed, target, now, desired.describe(state)))
        logger.info("%s: scaled %s -> %s", game.slug, observed, target)

    await db.flush()
    return results


def _scale_audit(game: Game, observed: int, target: int, now: datetime, detail: str) -> AuditLog:
    return AuditLog(
        at=now,
        actor="reconciler",
        game_slug=game.slug,
        action="scale",
        from_value=f"{observed} replica{'s' if observed != 1 else ''}",
        to_value=f"{target} replica{'s' if target != 1 else ''}",
        detail=f"{game.namespace}/{game.deployment}; desired: {detail}",
    )


class Reconciler:
    """The background loop. Started from the app's lifespan when GAMES_RECONCILER_ENABLED."""

    def __init__(self, session_factory, kube_factory, interval: float, dry_run: bool):
        self._session_factory = session_factory
        self._kube_factory = kube_factory
        self._interval = interval
        self._dry_run = dry_run
        self._kick = asyncio.Event()
        self._task: asyncio.Task | None = None

    def kick(self) -> None:
        """Run a pass now (after a change), instead of at the next tick."""
        self._kick.set()

    async def run_pass(self) -> list[GameResult] | None:
        async with self._session_factory() as db:
            try:
                results = await reconcile_once(db, self._kube_factory(), dry_run=self._dry_run)
                await db.commit()
                return results
            except Exception:
                await db.rollback()
                raise

    async def _loop(self) -> None:
        while True:
            try:
                await self.run_pass()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - keep the loop alive; the next pass retries
                logger.exception("reconcile pass failed")
            try:
                await asyncio.wait_for(self._kick.wait(), timeout=self._interval)
            except TimeoutError:
                pass
            self._kick.clear()

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop(), name="reconciler")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None


_reconciler: Reconciler | None = None


def get_reconciler() -> Reconciler | None:
    return _reconciler


def set_reconciler(r: Reconciler | None) -> None:
    global _reconciler
    _reconciler = r


def kick() -> None:
    if _reconciler is not None:
        _reconciler.kick()
