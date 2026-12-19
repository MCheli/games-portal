"""Super-admin pages: every game, its manager emails, and the audit log."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.dependencies import require_super_admin
from app.models import AuditLog, Game, GameManager, User, utcnow
from app.services import desired, invites
from app.services.access import normalize_email

router = APIRouter()

# Kubernetes names: a DNS-1123 label (namespace) and subdomain (Deployment).
_DNS_LABEL = re.compile(r"^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$")
_DNS_SUBDOMAIN = re.compile(r"^[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?$")
_SLUG = re.compile(r"^[a-z0-9]([-a-z0-9]{0,62}[a-z0-9])?$")
JOIN_STEPS_MAX = 2000


def _check_namespace(v: str | None) -> str | None:
    if v is not None and not _DNS_LABEL.match(v):
        raise ValueError("not a valid Kubernetes namespace name")
    return v


def _check_deployment(v: str | None) -> str | None:
    if v is not None and not _DNS_SUBDOMAIN.match(v):
        raise ValueError("not a valid Kubernetes Deployment name")
    return v


Namespace = Annotated[str, AfterValidator(_check_namespace)]
DeploymentName = Annotated[str, AfterValidator(_check_deployment)]


class GameFields(BaseModel):
    display_name: str = Field(min_length=1, max_length=200)
    namespace: Namespace
    deployment: DeploymentName
    connect_info: str = Field(default="", max_length=500)
    join_steps: str = Field(default="", max_length=JOIN_STEPS_MAX)
    typical_start_minutes: int = Field(default=5, ge=1, le=120)


class GameCreate(GameFields):
    slug: str
    managers: list[EmailStr] = []

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        if not _SLUG.match(v):
            raise ValueError("lowercase letters, digits and dashes only")
        return v


class GameUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    namespace: Namespace | None = None
    deployment: DeploymentName | None = None
    connect_info: str | None = Field(default=None, max_length=500)
    join_steps: str | None = Field(default=None, max_length=JOIN_STEPS_MAX)
    typical_start_minutes: int | None = Field(default=None, ge=1, le=120)


class ManagersIn(BaseModel):
    emails: list[EmailStr]


class InviteIn(BaseModel):
    email: EmailStr


def _admin_game_json(game: Game) -> dict:
    return {
        "slug": game.slug,
        "display_name": game.display_name,
        "namespace": game.namespace,
        "deployment": game.deployment,
        "connect_info": game.connect_info,
        "join_steps": game.join_steps,
        "typical_start_minutes": game.typical_start_minutes,
        "managers": sorted(m.email for m in game.managers),
    }


async def _game(db: AsyncSession, slug: str) -> Game:
    game = await db.scalar(
        select(Game).where(Game.slug == slug).options(selectinload(Game.managers))
    )
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such game")
    return game


def _audit(actor: str, slug: str, action: str, frm=None, to=None, detail=None) -> AuditLog:
    return AuditLog(
        at=utcnow(),
        actor=actor,
        game_slug=slug,
        action=action,
        from_value=frm,
        to_value=to,
        detail=detail,
    )


async def _send_invites(
    db: AsyncSession, admin: User, game: Game, emails: list[str], *, resend: bool = False
) -> list[dict]:
    """Email each address its invite, after the save is committed, and audit each outcome.
    A failed send never fails the request; the result goes back to the admin."""
    results = []
    for email in emails:
        result = await invites.send(email, game.display_name)
        action = "invite_sent" if result.sent else "invite_failed"
        detail = ("resent by the admin; " if resend else "") + result.detail
        db.add(_audit(admin.email, game.slug, action, to=email, detail=detail))
        results.append(result.as_json())
    if results:
        await db.flush()
    return results


@router.get("/games")
async def admin_games(
    _admin: User = Depends(require_super_admin), db: AsyncSession = Depends(get_db)
) -> list[dict]:
    games = await db.scalars(
        select(Game).order_by(Game.display_name).options(selectinload(Game.managers))
    )
    return [_admin_game_json(g) for g in games]


@router.post("/games", status_code=status.HTTP_201_CREATED)
async def create_game(
    payload: GameCreate,
    admin: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if await db.scalar(select(Game.id).where(Game.slug == payload.slug)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A game with that slug already exists")
    game = Game(**payload.model_dump(exclude={"managers"}))
    emails = sorted({normalize_email(e) for e in payload.managers})
    game.managers = [GameManager(email=e, added_by=admin.email) for e in emails]
    db.add(game)
    await db.flush()
    # New games start off.
    await desired.set_state(
        db, game, desired.Target(desired.OFF), admin.email, "game_added", previous=None
    )
    db.add(
        _audit(
            admin.email,
            game.slug,
            "game_added",
            to=f"{game.namespace}/{game.deployment}",
            detail="managers: " + (", ".join(emails) or "none"),
        )
    )
    await db.commit()
    sent = await _send_invites(db, admin, game, emails)
    return _admin_game_json(await _game(db, game.slug)) | {"invites": sent}


@router.patch("/games/{slug}")
async def update_game(
    slug: str,
    payload: GameUpdate,
    admin: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    game = await _game(db, slug)
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is None:
            continue
        old = getattr(game, field)
        if old != value:
            setattr(game, field, value)
            db.add(_audit(admin.email, slug, f"edit_{field}", str(old), str(value)))
    await db.flush()
    return _admin_game_json(game)


@router.put("/games/{slug}/managers")
async def set_managers(
    slug: str,
    payload: ManagersIn,
    admin: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    game = await _game(db, slug)
    old = {m.email for m in game.managers}
    new = {normalize_email(e) for e in payload.emails}
    added: list[str] = []
    if old != new:
        game.managers = [m for m in game.managers if m.email in new] + [
            GameManager(email=e, added_by=admin.email) for e in sorted(new - old)
        ]
        added, removed = sorted(new - old), sorted(old - new)
        db.add(
            _audit(
                admin.email,
                slug,
                "managers",
                ", ".join(sorted(old)) or "none",
                ", ".join(sorted(new)) or "none",
                "; ".join(
                    p
                    for p in (
                        "added " + ", ".join(added) if added else "",
                        "removed " + ", ".join(removed) if removed else "",
                    )
                    if p
                ),
            )
        )
        await db.commit()
    # Only addresses new to this list get an invite; re-saving the same list sends nothing.
    sent = await _send_invites(db, admin, game, added)
    return _admin_game_json(await _game(db, slug)) | {"invites": sent}


@router.post("/games/{slug}/managers/invite")
async def resend_invite(
    slug: str,
    payload: InviteIn,
    admin: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Send one current manager their invite again (or for the first time, for managers added
    before invites existed)."""
    game = await _game(db, slug)
    email = normalize_email(payload.email)
    if email not in {m.email for m in game.managers}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That address doesn't manage this game")
    (result,) = await _send_invites(db, admin, game, [email], resend=True)
    return result


@router.get("/audit")
async def audit_log(
    _admin: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
    game: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict]:
    query = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if game:
        query = query.where(AuditLog.game_slug == game)
    return [
        {
            "id": a.id,
            "at": a.at.isoformat(),
            "actor": a.actor,
            "game": a.game_slug,
            "action": a.action,
            "from": a.from_value,
            "to": a.to_value,
            "detail": a.detail,
        }
        for a in await db.scalars(query)
    ]


@router.get("/users")
async def users(
    _admin: User = Depends(require_super_admin), db: AsyncSession = Depends(get_db)
) -> list[dict]:
    """Who has signed in (so Mark can copy a friend's exact Google email onto a list)."""
    rows = await db.scalars(select(User).order_by(User.last_login_at.desc().nulls_last()))
    return [
        {
            "email": u.email,
            "name": u.name,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        }
        for u in rows
    ]
