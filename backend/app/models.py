"""Database models.

Desired state is a history: every change inserts a row into desired_states, and a game's
current desired state is its newest row (highest id). A row's `mode` is a plain string, checked
by the app (app.services.desired.MODES), and `params` is free-form JSON for mode-specific data.
So a later mode such as "schedule" is another value of `mode` with its rules in `params`: no
enum type or check constraint to migrate, and old rows keep reading the same way.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(200))
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Bumped on sign-out: every session cookie issued before stops working.
    session_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Game(Base):
    __tablename__ = "games"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(200))
    namespace: Mapped[str] = mapped_column(String(63))
    deployment: Mapped[str] = mapped_column(String(253))
    # The join address players type into the game (host:port), shown with a copy button.
    connect_info: Mapped[str] = mapped_column(Text, default="", server_default="")
    # How to join, one step per line; {address}, {host} and {port} are filled in from
    # connect_info when shown (app.services.views.join_json). Edited on the admin page.
    join_steps: Mapped[str] = mapped_column(Text, default="", server_default="")
    typical_start_minutes: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Written by the reconciler when it scales: the start and stop windows in /api/status
    # are measured from these.
    last_scaled_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_scaled_down_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    managers: Mapped[list[GameManager]] = relationship(
        back_populates="game", cascade="all, delete-orphan", order_by="GameManager.email"
    )


class GameManager(Base):
    __tablename__ = "game_managers"
    __table_args__ = (UniqueConstraint("game_id", "email", name="uq_game_managers_game_email"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    added_by: Mapped[str | None] = mapped_column(String(320))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    game: Mapped[Game] = relationship(back_populates="managers")


class DesiredState(Base):
    __tablename__ = "desired_states"

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    # "off" | "on_until" | "always_on" today; see the module docstring.
    mode: Mapped[str] = mapped_column(String(32))
    until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    params: Mapped[dict | None] = mapped_column(JSONType)
    set_by: Mapped[str] = mapped_column(String(320))
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(320))
    # The slug, not a foreign key, so entries outlive a renamed or removed game.
    game_slug: Mapped[str | None] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(64))
    from_value: Mapped[str | None] = mapped_column(Text)
    to_value: Mapped[str | None] = mapped_column(Text)
    detail: Mapped[str | None] = mapped_column(Text)


class IssueReport(Base):
    """A problem a signed-in friend reported. Emailed to Mark; he may start a look-only agent
    investigation from the email's link (app.services.reports)."""

    __tablename__ = "issue_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    reporter_email: Mapped[str] = mapped_column(String(320), index=True)
    # The game it is about (slug, not a key, like the audit log), or None for the site itself.
    game_slug: Mapped[str | None] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text)
    # sent | failed | not_configured
    email_status: Mapped[str] = mapped_column(String(32), default="not_configured")
    # The investigate link's one-time secret part; cleared state lives in the columns below.
    token_nonce: Mapped[str] = mapped_column(String(64), unique=True)
    investigated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    investigated_by: Mapped[str | None] = mapped_column(String(320))
    # dispatched | not_configured | failed, and what the bus said (no secrets).
    dispatch_status: Mapped[str | None] = mapped_column(String(32))
    dispatch_detail: Mapped[str | None] = mapped_column(Text)
    # The agent's finding (its final report), polled from the dispatch bus once it finished.
    finding: Mapped[str | None] = mapped_column(Text)
    finding_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
