"""The session cookie: HttpOnly, SameSite=Lax, Path=/, host-only.

With GAMES_COOKIE_SECURE (production) it is named "__Host-session": the browser keeps such a
cookie only if it is Secure, host-only and Path=/, so no other host under markcheli.com and no
plain-HTTP page can set or overwrite it.
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import Response

from app.config import settings

SESSION_COOKIE = "session"


def session_cookie_name() -> str:
    return f"__Host-{SESSION_COOKIE}" if settings.COOKIE_SECURE else SESSION_COOKIE


def read_session_cookie(request: Request) -> str | None:
    return request.cookies.get(session_cookie_name())


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=session_cookie_name(),
        value=token,
        max_age=settings.JWT_EXPIRE_DAYS * 24 * 60 * 60,
        path="/",
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=session_cookie_name(),
        path="/",
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )
