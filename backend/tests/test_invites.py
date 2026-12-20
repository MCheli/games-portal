"""The invite email to newly added managers, and the admin's "Resend invite"."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import AuditLog, GameManager
from app.services import invites, reports

ADMIN = "admin@example.com"
FRIEND = "friend@example.com"
PAL = "pal@example.com"


@pytest.fixture
def sent(monkeypatch):
    """Email switched on, with send_email captured instead of talking to a provider."""
    out = []
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "x")
    monkeypatch.setattr(settings, "SMTP_USERNAME", "portal@example.com")
    monkeypatch.setattr(settings, "CF_EMAIL_TOKEN", "")
    monkeypatch.setattr(settings, "PUBLIC_URL", "https://games.example.com")

    def capture(msg):
        out.append(msg)
        return reports.SendResult("smtp")

    monkeypatch.setattr(reports, "send_email", capture)
    return out


@pytest.fixture
async def mc(make_game, kube):
    game = await make_game("minecraft", managers=[FRIEND])
    kube.add("minecraft", "minecraft", replicas=0)
    return game


async def _audit(db, action):
    return list(
        await db.scalars(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id))
    )


def test_invite_text():
    msg = invites.compose("pal@example.com", "Minecraft")
    assert msg["Subject"] == "You can now run Minecraft on Mark's games site"
    assert msg["To"] == "pal@example.com"
    body = msg.get_content()
    assert body.startswith(
        "🤖 This is an automated message from Mark's games site, built by Claude"
    )
    assert "Mark didn't type it." in body.splitlines()[0]
    lines = body.splitlines()
    assert any(
        ln.startswith("Hi! Mark added you to Minecraft")
        and ln.endswith(f"turn it on and off yourself at {settings.PUBLIC_URL.rstrip('/')}")
        for ln in lines
    )
    assert "using this address: pal@example.com" in body
    assert (
        "pick how long to turn it on for (6 hours, 1 day or 3 days)" in body
    )  # the card's buttons


async def test_new_address_gets_one_invite(client_for, mc, db, sent):
    admin = await client_for(ADMIN)
    r = await admin.put(
        "/api/admin/games/minecraft/managers", json={"emails": [FRIEND, "Pal@Example.com"]}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["managers"] == [FRIEND, PAL]
    assert body["invites"] == [{"email": PAL, "status": "sent", "detail": "via smtp"}]
    assert [m["To"] for m in sent] == [PAL]  # FRIEND was already a manager
    assert sent[0]["Subject"] == "You can now run MINECRAFT on Mark's games site"
    assert sent[0].get_content().splitlines()[2].endswith("yourself at https://games.example.com")
    (row,) = await _audit(db, "invite_sent")
    assert row.actor == ADMIN and row.to_value == PAL and row.game_slug == "minecraft"


async def test_unchanged_list_sends_nothing(client_for, mc, db, sent):
    admin = await client_for(ADMIN)
    for _ in range(2):
        r = await admin.put("/api/admin/games/minecraft/managers", json={"emails": [FRIEND]})
        assert r.status_code == 200 and r.json()["invites"] == []
    # Removing someone sends nothing either.
    r = await admin.put("/api/admin/games/minecraft/managers", json={"emails": []})
    assert r.json()["invites"] == []
    assert sent == []
    assert await _audit(db, "invite_sent") == [] and await _audit(db, "invite_failed") == []


async def test_new_game_invites_its_managers(client_for, kube, db, sent):
    admin = await client_for(ADMIN)
    r = await admin.post(
        "/api/admin/games",
        json={
            "slug": "valheim",
            "display_name": "Valheim",
            "namespace": "valheim",
            "deployment": "valheim",
            "managers": [PAL, "PAL@example.com"],
        },
    )
    assert r.status_code == 201, r.text
    assert [i["email"] for i in r.json()["invites"]] == [PAL]
    assert [m["Subject"] for m in sent] == ["You can now run Valheim on Mark's games site"]


async def test_failed_send_does_not_block_the_save(client_for, mc, db, sent, monkeypatch):
    def boom(_msg):
        raise reports.EmailSendError(
            "Cloudflare answered HTTP 403: 10208 email.sending.error.email.recipient_plan_restricted",
            status=403,
            codes=(10208,),
        )

    monkeypatch.setattr(reports, "send_email", boom)
    admin = await client_for(ADMIN)
    r = await admin.put("/api/admin/games/minecraft/managers", json={"emails": [FRIEND, PAL]})
    assert r.status_code == 200, r.text
    assert r.json()["managers"] == [FRIEND, PAL]
    (invite,) = r.json()["invites"]
    assert invite["status"] == "failed" and "10208" in invite["detail"]
    saved = await db.scalars(select(GameManager.email).where(GameManager.game_id == mc.id))
    assert sorted(saved) == [FRIEND, PAL]
    (row,) = await _audit(db, "invite_failed")
    assert row.to_value == PAL and "10208" in row.detail
    assert len(await _audit(db, "managers")) == 1


async def test_no_email_configured_is_reported_not_raised(client_for, mc, db, monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "CF_EMAIL_TOKEN", "")
    admin = await client_for(ADMIN)
    r = await admin.put("/api/admin/games/minecraft/managers", json={"emails": [FRIEND, PAL]})
    assert r.status_code == 200
    assert r.json()["invites"][0]["status"] == "not_configured"


async def test_resend_is_admin_only_and_audited(client_for, mc, db, sent):
    url = "/api/admin/games/minecraft/managers/invite"
    friend = await client_for(FRIEND)  # a manager of the game, not an admin
    assert (await friend.post(url, json={"email": FRIEND})).status_code == 403
    assert (await (await client_for(None)).post(url, json={"email": FRIEND})).status_code == 401
    assert sent == []

    admin = await client_for(ADMIN)
    r = await admin.post(url, json={"email": "Friend@Example.com"})
    assert r.status_code == 200, r.text
    assert r.json() == {"email": FRIEND, "status": "sent", "detail": "via smtp"}
    assert [m["To"] for m in sent] == [FRIEND]
    (row,) = await _audit(db, "invite_sent")
    assert row.actor == ADMIN and row.to_value == FRIEND and row.detail.startswith("resent")

    # Only current managers, only real games.
    assert (await admin.post(url, json={"email": PAL})).status_code == 404
    r = await admin.post("/api/admin/games/nope/managers/invite", json={"email": FRIEND})
    assert r.status_code == 404
    assert len(sent) == 1
