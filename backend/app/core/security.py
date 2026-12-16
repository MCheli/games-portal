"""Session tokens: a signed JWT (sub = user id, sv = the user's session version)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from app.config import settings

# A cookie older than this is re-issued on the next request (sliding 30-day session).
REFRESH_AFTER = timedelta(days=1)


@dataclass(frozen=True)
class SessionToken:
    user_id: UUID
    issued_at: int
    session_version: int


def create_session_token(user_id: UUID, session_version: int = 0) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.JWT_EXPIRE_DAYS)).timestamp()),
        "sv": session_version,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_session_token(token: str) -> SessionToken | None:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        return SessionToken(
            user_id=UUID(payload["sub"]),
            issued_at=int(payload["iat"]),
            session_version=int(payload.get("sv", 0)),
        )
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        return None


def needs_refresh(token: SessionToken) -> bool:
    age = datetime.now(UTC).timestamp() - token.issued_at
    return age > REFRESH_AFTER.total_seconds()
