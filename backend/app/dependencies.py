"""FastAPI dependencies: the signed-in user, and super-admin-only routes."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cookies import read_session_cookie, set_session_cookie
from app.core.security import create_session_token, decode_session_token, needs_refresh
from app.db.session import get_db
from app.models import User
from app.services.access import is_super_admin


async def user_from_cookie(db: AsyncSession, raw: str | None) -> User | None:
    token = decode_session_token(raw) if raw else None
    if token is None:
        return None
    user = await db.scalar(select(User).where(User.id == token.user_id))
    if user is None or token.session_version != (user.session_version or 0):
        return None
    return user


async def get_current_user(
    request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> User:
    raw = read_session_cookie(request)
    user = await user_from_cookie(db, raw)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    token = decode_session_token(raw)
    if token is not None and needs_refresh(token):
        set_session_cookie(response, create_session_token(user.id, user.session_version or 0))
    return user


async def require_super_admin(user: User = Depends(get_current_user)) -> User:
    if not is_super_admin(user.email):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the portal's admin can do that")
    return user
