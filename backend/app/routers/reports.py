"""Report an issue (any signed-in user) and investigate one (super admins only).

See app.services.reports for the whole flow and why each check is there.
"""

from __future__ import annotations

import asyncio
import logging
import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.ratelimit import RateLimiter
from app.db.session import get_db
from app.dependencies import get_current_user, require_super_admin
from app.models import AuditLog, Game, IssueReport, User
from app.services import reports
from app.services.access import can_manage

logger = logging.getLogger("games.reports")
router = APIRouter()

# Per person: 3 an hour and 10 a day. Everyone together: 20 an hour (so a burst of new
# accounts can't flood Mark's inbox).
REPORT_LIMIT_HOUR = RateLimiter(limit=3, window_seconds=3600)
REPORT_LIMIT_DAY = RateLimiter(limit=10, window_seconds=86400)
REPORT_LIMIT_GLOBAL = RateLimiter(limit=20, window_seconds=3600)
# How many running investigations one admin list asks the dispatch bus about (5 s each at most).
POLL_PER_LIST = 3


class ReportIn(BaseModel):
    text: str = Field(min_length=reports.MIN_CHARS, max_length=reports.MAX_CHARS)
    game_slug: str | None = Field(default=None, max_length=64)


class InvestigateIn(BaseModel):
    token: str = Field(min_length=1, max_length=1000)
    csrf: str = Field(min_length=1, max_length=200)


def _limited(limiter: RateLimiter, key: str) -> None:
    wait = limiter.hit(key)
    if wait is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "You've sent several reports already; please try again later.",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )


def _report_json(r: IssueReport) -> dict:
    return {
        "id": r.id,
        "created_at": r.created_at.isoformat(),
        "reporter_email": r.reporter_email,
        "game": r.game_slug,
        "text": r.text,
        "email_status": r.email_status,
        "investigated_at": r.investigated_at.isoformat() if r.investigated_at else None,
        "investigated_by": r.investigated_by,
        "dispatch_status": r.dispatch_status,
        "dispatch_detail": r.dispatch_detail,
        "finding": r.finding,
        "finding_at": r.finding_at.isoformat() if r.finding_at else None,
    }


@router.post("/reports", status_code=status.HTTP_201_CREATED)
async def create_report(
    payload: ReportIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    text = reports.clean_text(payload.text)
    if len(text) < reports.MIN_CHARS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Please write at least {reports.MIN_CHARS} characters.",
        )
    game = None
    if payload.game_slug:
        game = await db.scalar(select(Game).where(Game.slug == payload.game_slug))
        if game is None or not await can_manage(db, user.email, game):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No such game")
    _limited(REPORT_LIMIT_GLOBAL, "*")
    _limited(REPORT_LIMIT_HOUR, user.email)
    _limited(REPORT_LIMIT_DAY, user.email)

    report = IssueReport(
        created_at=reports.now_utc(),
        reporter_email=user.email,
        game_slug=game.slug if game else None,
        text=text,
        email_status="not_configured",
        token_nonce=reports.new_nonce(),
    )
    db.add(report)
    await db.flush()
    db.add(
        AuditLog(
            at=report.created_at,
            actor=user.email,
            game_slug=report.game_slug,
            action="issue_reported",
            detail=f"report #{report.id}",
        )
    )
    await db.commit()

    if settings.email_configured:
        msg = reports.compose_email(
            report, game.display_name if game else None, reports.investigate_url(report)
        )
        try:
            sent = await asyncio.to_thread(reports.send_email, msg)
            report.email_status = "sent"
            logger.info(
                "report %s: emailed via %s%s",
                report.id,
                getattr(sent, "provider", settings.email_provider),
                f" (message_id {sent.message_id})" if getattr(sent, "message_id", "") else "",
            )
        except Exception as exc:  # noqa: BLE001 - Cloudflare, SMTP, TLS and socket errors
            logger.error("report %s: email failed: %s: %s", report.id, type(exc).__name__, exc)
            report.email_status = "failed"
        await db.commit()
    return {"id": report.id, "emailed": report.email_status == "sent"}


@router.get("/admin/reports")
async def list_reports(
    _admin: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict]:
    await _poll_findings(db)
    rows = await db.scalars(select(IssueReport).order_by(IssueReport.id.desc()).limit(limit))
    return [_report_json(r) for r in rows]


async def _poll_findings(db: AsyncSession) -> None:
    """Fetch the finding of the newest few investigations still running (the bus keeps the
    session's final report; nothing in the agent's pod can write here). Idempotent: once a
    finding is stored the report is never asked about again."""
    if not settings.dispatch_configured:
        return
    pending = await db.scalars(
        select(IssueReport)
        .where(IssueReport.dispatch_status == "dispatched", IssueReport.finding.is_(None))
        .order_by(IssueReport.id.desc())
        .limit(POLL_PER_LIST)
    )
    for report in list(pending):
        found = await reports.fetch_finding(report)
        if found is None or not found.finished:
            continue
        report.finding = found.text or f"(The session ended {found.state or 'without a report'}.)"
        report.finding_at = reports.now_utc()
        db.add(
            AuditLog(
                at=report.finding_at,
                actor="session-dispatch",
                game_slug=report.game_slug,
                action="issue_finding",
                to_value=found.state or None,
                detail=f"report #{report.id}: finding stored ({len(report.finding)} characters)",
            )
        )
    await db.flush()


async def _from_link(db: AsyncSession, token: str, *, lock: bool = False) -> IssueReport:
    try:
        report_id, nonce = reports.read_token(token)
        query = select(IssueReport).where(IssueReport.id == report_id)
        if lock:
            query = query.with_for_update()
        return reports.check_link(await db.scalar(query), nonce)
    except reports.LinkError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None


async def _game_for(db: AsyncSession, report: IssueReport) -> Game | None:
    if not report.game_slug:
        return None
    return await db.scalar(select(Game).where(Game.slug == report.game_slug))


@router.get("/reports/investigate")
async def investigate_page(
    token: str = Query(min_length=1, max_length=1000),
    admin: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """What the investigate page shows. Reads only: no side effects."""
    report = await _from_link(db, token)
    game = await _game_for(db, report)
    return {
        "report": _report_json(report),
        "game_name": game.display_name if game else None,
        "used": report.investigated_at is not None,
        "csrf": reports.csrf_token(admin.id, report),
        "dispatch_configured": settings.dispatch_configured,
        "brief": reports.build_brief(report, game),
    }


@router.post("/reports/{report_id}/investigate")
async def investigate(
    report_id: int,
    payload: InvestigateIn,
    request: Request,
    admin: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Mark's confirmation: use the link once and start the look-only investigation."""
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.allowed_origins_list:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cross-site request refused")
    report = await _from_link(db, payload.token, lock=True)
    if report.id != report_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link isn't valid.")
    if not reports.check_csrf(admin.id, report, payload.csrf):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The page expired; open the link again.")
    # Single use, atomically: only the request that flips investigated_at from NULL goes on.
    claimed = await db.execute(
        update(IssueReport)
        .where(IssueReport.id == report.id, IssueReport.investigated_at.is_(None))
        .values(investigated_at=reports.now_utc(), investigated_by=admin.email)
        .returning(IssueReport.id)
    )
    if claimed.scalar() is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This report was already sent to an agent.")
    await db.refresh(report)

    game = await _game_for(db, report)
    brief = reports.build_brief(report, game)
    result = await reports.dispatch(report, brief)
    report.dispatch_status = result.status
    report.dispatch_detail = result.detail
    if result.status == "failed":
        # Nothing started (a limit, or the bus was unreachable): release the link so Mark can
        # try again later. The dispatch key stays the same, so a retry can't start two sessions.
        report.investigated_at = None
        report.investigated_by = None
    db.add(
        AuditLog(
            at=reports.now_utc(),
            actor=admin.email,
            game_slug=report.game_slug,
            action="issue_investigate",
            to_value=result.status,
            detail=f"report #{report.id}: {result.detail}",
        )
    )
    await db.flush()
    return {
        "dispatch_status": result.status,
        "detail": result.detail,
        "brief": brief,
        "report": _report_json(report),
    }
