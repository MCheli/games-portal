"""State-changing /api requests are refused when their Origin header names another site."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.origin import SameOriginWritesMiddleware, origin_allowed

ALLOWED = ["https://games.example.com"]


@pytest.mark.parametrize(
    ("origin", "host", "ok"),
    [
        (None, "games.example.com", True),  # not a browser
        ("https://games.example.com", "games.example.com", True),
        ("https://games.example.com", "10.0.0.5:8000", True),  # configured origin, odd Host
        ("http://127.0.0.1:5173", "127.0.0.1:5173", True),  # same host as the request
        ("https://GAMES.example.com", "games.example.com", True),
        ("https://other.example.com", "games.example.com", False),  # same site, other host
        ("https://evil.example", "games.example.com", False),
        ("https://games.example.com.evil.example", "games.example.com", False),
        ("null", "games.example.com", False),
        ("", "games.example.com", False),
        ("https://evil.example", None, False),
    ],
)
def test_origin_allowed(origin, host, ok):
    assert origin_allowed(origin, host, ALLOWED) is ok


@pytest.fixture
def small_app():
    app = FastAPI()
    app.add_middleware(SameOriginWritesMiddleware)

    @app.post("/api/thing")
    @app.get("/api/thing")
    async def thing():
        return {"ok": True}

    @app.post("/elsewhere")
    async def elsewhere():
        return {"ok": True}

    return app


async def test_cross_site_writes_are_refused(small_app):
    async with AsyncClient(transport=ASGITransport(app=small_app), base_url="http://test") as c:
        assert (await c.post("/api/thing")).status_code == 200
        assert (await c.post("/api/thing", headers={"Origin": "http://test"})).status_code == 200
        # The defaults in tests: GAMES_ALLOWED_ORIGINS holds the Vite dev server.
        ok = await c.post("/api/thing", headers={"Origin": "http://localhost:5173"})
        assert ok.status_code == 200

        r = await c.post("/api/thing", headers={"Origin": "https://evil.example"})
        assert r.status_code == 403 and r.json() == {"detail": "Cross-site request refused"}
        assert (await c.post("/api/thing", headers={"Origin": "null"})).status_code == 403

        # Reads and non-API paths are not affected.
        assert (
            await c.get("/api/thing", headers={"Origin": "https://evil.example"})
        ).status_code == 200
        r = await c.post("/elsewhere", headers={"Origin": "https://evil.example"})
        assert r.status_code == 200
