"""Shared fixtures: a Postgres test database, a fake Kubernetes client, signed-in clients.

One session-scoped engine; each test runs inside a transaction that is rolled back afterwards.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

TEST_DB_URL = os.environ.get(
    "GAMES_TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5433/games_test",
)

# Before any app module reads its settings.
os.environ["GAMES_DATABASE_URL"] = TEST_DB_URL
os.environ.setdefault("GAMES_JWT_SECRET", "test-secret-key-do-not-use-in-prod")
os.environ["GAMES_SUPER_ADMINS"] = "admin@example.com, Boss@Example.com"
os.environ["GAMES_K8S_MODE"] = "disabled"
os.environ["GAMES_RECONCILER_ENABLED"] = "false"
os.environ["GAMES_COOKIE_SECURE"] = "false"
os.environ["GAMES_ENV"] = "test"

from app import models  # noqa: F401
from app.db.base import Base
from tests.fakes import FakeKube


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def engine():
    eng = create_async_engine(TEST_DB_URL, poolclass=NullPool)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db(engine) -> AsyncIterator[AsyncSession]:
    connection = await engine.connect()
    transaction = await connection.begin()
    session = async_sessionmaker(
        bind=connection,
        expire_on_commit=False,
        class_=AsyncSession,
        join_transaction_mode="create_savepoint",
    )()
    try:
        yield session
    finally:
        await session.close()
        if transaction.is_active:
            await transaction.rollback()
        await connection.close()


@pytest.fixture
def kube():
    from app.routers import games as games_router
    from app.services import kube as kube_module
    from app.services import logview

    fake = FakeKube()
    kube_module.set_kube(fake)
    logview.reset()
    games_router.LOG_LIMIT_PER_USER.reset()
    games_router.LOG_LIMIT_GLOBAL.reset()
    from app.routers import reports as reports_router

    for limiter in (
        reports_router.REPORT_LIMIT_HOUR,
        reports_router.REPORT_LIMIT_DAY,
        reports_router.REPORT_LIMIT_GLOBAL,
    ):
        limiter.reset()
    yield fake
    kube_module.set_kube(None)


@pytest_asyncio.fixture(loop_scope="session")
async def make_game(db):
    from app.models import Game, GameManager

    async def _make(slug="mc", namespace=None, deployment=None, managers=(), start_minutes=3):
        game = Game(
            slug=slug,
            display_name=slug.upper(),
            namespace=namespace or slug,
            deployment=deployment or slug,
            connect_info=f"{slug}.example.com",
            typical_start_minutes=start_minutes,
        )
        game.managers = [GameManager(email=e) for e in managers]
        db.add(game)
        await db.flush()
        return game

    return _make


@pytest_asyncio.fixture(loop_scope="session")
async def client_for(db, kube):
    """client_for(email) -> an httpx client signed in as that user (None: signed out)."""
    from httpx import ASGITransport, AsyncClient

    from app.core.security import create_session_token
    from app.db.session import get_db
    from app.main import app
    from app.models import User

    async def _get_db():
        yield db
        await db.flush()

    app.dependency_overrides[get_db] = _get_db
    clients = []

    async def _make(email: str | None):
        client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        if email is not None:
            user = User(email=email.lower(), name=email.split("@")[0])
            db.add(user)
            await db.flush()
            client.cookies.set("session", create_session_token(user.id, 0))
        clients.append(client)
        return client

    yield _make
    for c in clients:
        await c.aclose()
    app.dependency_overrides.clear()
