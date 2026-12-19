"""State-changing /api requests must come from the portal's own pages.

Browsers send an Origin header with every POST, PUT, PATCH and DELETE. One that names another
site is refused before the request reaches a route. The session cookie is SameSite=Lax
already; this also covers pages on other hosts of the same registrable domain, which SameSite
treats as the same site. Requests without an Origin header (curl, the monitor, tests) pass:
they carry no browser's cookies.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def origin_allowed(origin: str | None, host: str | None, allowed: list[str]) -> bool:
    """No Origin header, a configured origin (GAMES_ALLOWED_ORIGINS), or the host being asked."""
    if origin is None:
        return True
    if origin in allowed:
        return True
    try:
        netloc = urlsplit(origin).netloc
    except ValueError:
        return False
    return bool(netloc) and host is not None and netloc.lower() == host.lower()


class SameOriginWritesMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method not in _SAFE_METHODS and request.url.path.startswith("/api/"):
            if not origin_allowed(
                request.headers.get("origin"),
                request.headers.get("host"),
                settings.allowed_origins_list,
            ):
                return JSONResponse(
                    status_code=403, content={"detail": "Cross-site request refused"}
                )
        return await call_next(request)
