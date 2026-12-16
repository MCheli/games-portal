"""The reconciler against a fake Kubernetes client."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text

from app.models import AuditLog, DesiredState
from app.services import desired, reconciler
from app.services.desired import Target

NOW = datetime(2026, 12, 16, 20, 0, tzinfo=UTC)


async def set_mode(db, game, mode, until=None, at=NOW):
    return await desired.set_state(
        db, game, Target(mode, until), "tester@example.com", "test", previous=None, now=at
    )


async def audits(db, action=None):
    q = select(AuditLog).order_by(AuditLog.id)
    if action:
        q = q.where(AuditLog.action == action)
    return list(await db.scalars(q))


async def test_off_game_is_scaled_down_and_audited(db, kube, make_game):
    game = await make_game("mc")
    await set_mode(db, game, desired.OFF)
    kube.add("mc", "mc", replicas=1)

    results = await reconciler.reconcile_once(db, kube, now=NOW)

    assert [(r.slug, r.target, r.observed, r.changed) for r in results] == [("mc", 0, 1, True)]
    assert kube.deployments[("mc", "mc")].spec_replicas == 0
    scale = await audits(db, "scale")
    assert [(a.actor, a.from_value, a.to_value) for a in scale] == [
        ("reconciler", "1 replica", "0 replicas")
    ]
    assert game.last_scaled_down_at == NOW


async def test_always_on_game_is_scaled_up(db, kube, make_game):
    game = await make_game("mc")
    await set_mode(db, game, desired.ALWAYS_ON)
    kube.add("mc", "mc", replicas=0)

    await reconciler.reconcile_once(db, kube, now=NOW)

    assert kube.deployments[("mc", "mc")].spec_replicas == 1
    assert game.last_scaled_up_at == NOW


async def test_a_second_pass_changes_nothing(db, kube, make_game):
    game = await make_game("mc")
    await set_mode(db, game, desired.ON_UNTIL, NOW + timedelta(hours=6))
    kube.add("mc", "mc", replicas=0)

    await reconciler.reconcile_once(db, kube, now=NOW)
    await reconciler.reconcile_once(db, kube, now=NOW + timedelta(minutes=1))
    await reconciler.reconcile_once(db, kube, now=NOW + timedelta(minutes=2))

    assert len(kube.writes()) == 1
    assert len(await audits(db, "scale")) == 1


async def test_window_ends_turns_the_game_off(db, kube, make_game):
    game = await make_game("mc")
    await set_mode(db, game, desired.ON_UNTIL, NOW + timedelta(hours=6))
    kube.add("mc", "mc", replicas=1)

    # Still inside the window: nothing happens.
    await reconciler.reconcile_once(db, kube, now=NOW + timedelta(hours=5, minutes=59))
    assert kube.writes() == []

    later = NOW + timedelta(hours=6, minutes=1)
    results = await reconciler.reconcile_once(db, kube, now=later)

    assert results[0].expired and results[0].changed
    assert kube.deployments[("mc", "mc")].spec_replicas == 0
    state = await desired.current_state(db, game.id)
    assert (state.mode, state.set_by, state.set_at) == (desired.OFF, "system", later)
    ended = await audits(db, "timer_ended")
    assert len(ended) == 1 and ended[0].to_value == "off"
    # Expiry is recorded once, not on every later pass.
    await reconciler.reconcile_once(db, kube, now=later + timedelta(minutes=1))
    assert len(await audits(db, "timer_ended")) == 1


async def test_restart_picks_up_state_from_the_database(db, kube, make_game):
    """A window that ended while the portal was down is enforced on the first pass, by a fresh
    reconciler that knows nothing but the database."""
    game = await make_game("mc")
    await set_mode(
        db, game, desired.ON_UNTIL, NOW - timedelta(hours=1), at=NOW - timedelta(hours=7)
    )
    kube.add("mc", "mc", replicas=1)

    reconciler._noted.clear()  # a new process
    await reconciler.reconcile_once(db, kube, now=NOW)

    assert kube.deployments[("mc", "mc")].spec_replicas == 0


async def test_only_the_allowed_calls_on_the_named_deployment(db, kube, make_game):
    ark = await make_game("ark", namespace="asa", deployment="asa")
    mc = await make_game("mc", namespace="minecraft", deployment="minecraft")
    await set_mode(db, ark, desired.ALWAYS_ON)
    await set_mode(db, mc, desired.OFF)
    kube.add("asa", "asa", replicas=0)
    kube.add("minecraft", "minecraft", replicas=1)

    await reconciler.reconcile_once(db, kube, now=NOW)

    assert {c[0] for c in kube.calls} <= {"get_scale", "set_scale"}
    assert {(c[1], c[2]) for c in kube.calls} == {("asa", "asa"), ("minecraft", "minecraft")}


async def test_a_cluster_error_on_one_game_does_not_stop_the_others(db, kube, make_game):
    a = await make_game("aaa")
    b = await make_game("bbb")
    await set_mode(db, a, desired.ALWAYS_ON)
    await set_mode(db, b, desired.ALWAYS_ON)
    kube.add("aaa", "aaa", replicas=0)
    kube.add("bbb", "bbb", replicas=0)
    kube.fail_reads.add(("aaa", "aaa"))

    results = await reconciler.reconcile_once(db, kube, now=NOW)

    assert results[0].error and not results[0].changed
    assert results[1].changed
    assert kube.deployments[("bbb", "bbb")].spec_replicas == 1


async def test_a_failed_scale_is_audited_once(db, kube, make_game):
    reconciler._noted.clear()
    game = await make_game("mc")
    await set_mode(db, game, desired.ALWAYS_ON)
    kube.add("mc", "mc", replicas=0)
    kube.fail_writes.add(("mc", "mc"))

    for minute in range(3):
        await reconciler.reconcile_once(db, kube, now=NOW + timedelta(minutes=minute))

    failed = await audits(db, "scale")
    assert len(failed) == 1 and failed[0].detail.endswith("HTTP 403 Forbidden")
    assert game.last_scaled_up_at is None

    kube.fail_writes.clear()
    await reconciler.reconcile_once(db, kube, now=NOW + timedelta(minutes=5))
    assert kube.deployments[("mc", "mc")].spec_replicas == 1
    assert len(await audits(db, "scale")) == 2


async def test_dry_run_changes_nothing_and_notes_it_once(db, kube, make_game):
    reconciler._noted.clear()
    game = await make_game("mc")
    await set_mode(db, game, desired.OFF)
    kube.add("mc", "mc", replicas=1)

    for minute in range(3):
        await reconciler.reconcile_once(db, kube, now=NOW + timedelta(minutes=minute), dry_run=True)

    assert kube.writes() == []
    notes = await audits(db, "scale")
    assert len(notes) == 1 and "dry run" in notes[0].detail


async def test_a_game_with_no_desired_state_is_kept_off(db, kube, make_game):
    await make_game("mc")
    kube.add("mc", "mc", replicas=1)
    await reconciler.reconcile_once(db, kube, now=NOW)
    assert kube.deployments[("mc", "mc")].spec_replicas == 0


async def test_skips_when_another_pass_holds_the_lock(db, engine, kube, make_game):
    game = await make_game("mc")
    await set_mode(db, game, desired.OFF)
    kube.add("mc", "mc", replicas=1)
    async with engine.connect() as other:
        await other.execute(
            text("SELECT pg_advisory_lock(:k)"), {"k": reconciler.ADVISORY_LOCK_KEY}
        )
        try:
            assert await reconciler.reconcile_once(db, kube, now=NOW) is None
        finally:
            await other.execute(
                text("SELECT pg_advisory_unlock(:k)"), {"k": reconciler.ADVISORY_LOCK_KEY}
            )
    assert kube.calls == []


async def test_history_is_kept(db, kube, make_game):
    game = await make_game("mc")
    await set_mode(db, game, desired.ALWAYS_ON, at=NOW - timedelta(hours=2))
    await set_mode(db, game, desired.OFF, at=NOW - timedelta(hours=1))
    rows = list(await db.scalars(select(DesiredState).where(DesiredState.game_id == game.id)))
    assert [r.mode for r in rows] == [desired.ALWAYS_ON, desired.OFF]
    assert (await desired.current_state(db, game.id)).mode == desired.OFF
    assert (await desired.current_states(db))[game.id].mode == desired.OFF
