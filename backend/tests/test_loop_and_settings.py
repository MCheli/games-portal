"""The background loop, the Kubernetes client's guard, and production settings."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import pytest

from app.config import DEV_JWT_SECRET, Settings, check_production_settings
from app.services import desired, reconciler
from app.services.kube import KubeError, RealKubeClient


async def test_kick_runs_a_pass_right_away(db, kube, make_game):
    game = await make_game("mc")
    await desired.set_state(db, game, desired.Target(desired.OFF), "x", "test", previous=None)
    kube.add("mc", "mc", replicas=1)

    passes = []

    @asynccontextmanager
    async def session_factory():
        try:
            yield db
        finally:
            passes.append(1)

    async def wait_for_passes(n):
        for _ in range(500):
            if len(passes) >= n:
                return
            await asyncio.sleep(0.01)
        raise AssertionError(f"only {len(passes)} passes ran")

    loop = reconciler.Reconciler(session_factory, lambda: kube, interval=3600, dry_run=False)
    loop.start()
    try:
        await wait_for_passes(1)  # the first pass runs at start
        assert kube.deployments[("mc", "mc")].spec_replicas == 0

        await desired.set_state(
            db, game, desired.Target(desired.ALWAYS_ON), "x", "test", previous=None
        )
        loop.kick()  # without the kick the next pass would be an hour away
        await wait_for_passes(2)
        assert kube.deployments[("mc", "mc")].spec_replicas == 1
    finally:
        await loop.stop()


def test_real_client_refuses_any_count_but_0_or_1():
    client = RealKubeClient("incluster", 1.0)
    with pytest.raises(KubeError):
        client.set_scale("asa", "asa", 2)


def test_real_client_without_cluster_config_raises_kube_error():
    client = RealKubeClient("incluster", 1.0)
    with pytest.raises(KubeError):
        client.get_scale("asa", "asa")


def test_production_refuses_public_defaults():
    errors = check_production_settings(
        Settings(
            ENV="production",
            JWT_SECRET=DEV_JWT_SECRET,
            DATABASE_URL="postgresql+asyncpg://games:changeme@db/games",
            COOKIE_SECURE=False,
            SUPER_ADMINS="",
        )
    )
    assert len(errors) == 4
    ok = Settings(
        ENV="production",
        JWT_SECRET="x" * 40,
        DATABASE_URL="postgresql+asyncpg://games:real-password@db/games",
        COOKIE_SECURE=True,
        SUPER_ADMINS="admin@example.com",
    )
    assert check_production_settings(ok) == []
    assert ok.super_admins == frozenset({"admin@example.com"})
