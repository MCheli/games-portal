"""The invite message an admin copies and sends themselves; the site sends no invite email."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import AuditLog, User
from app.services import invites, reports

ADMIN = "admin@example.com"
FRIEND = "friend@example.com"
PAL = "pal@example.com"


@pytest.fixture
def mail(monkeypatch):
    """Email switched on, with send_email captured: proves nothing is sent."""
    out = []
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "x")
    monkeypatch.setattr(settings, "CF_EMAIL_TOKEN", "")
    monkeypatch.setattr(reports, "send_email", lambda msg: out.append(msg))
    return out


@pytest.fixture
async def games(make_game, kube, monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_URL", "https://games.markcheli.com/")
    mc = await make_game("minecraft", managers=[FRIEND, PAL])
    ark = await make_game("ark", namespace="asa", deployment="asa", managers=[PAL])
    ark.display_name = "ARK: Survival Ascended"
    mc.display_name = "Minecraft"
    kube.add("minecraft", "minecraft", replicas=0)
    kube.add("asa", "asa", replicas=0)
    return ark, mc


def test_message_text():
    text = invites.message_for(PAL, ["ARK: Survival Ascended", "Minecraft"], "Pat Example")
    assert text.startswith(
        "Hi Pat! I've set you up to run ARK: Survival Ascended and Minecraft on my game "
        "servers, so you can turn them on and off yourself."
    )
    assert f"Go to {invites.site_url()} and sign in with Google" in text
    assert f"using this exact address: {PAL}" in text
    assert "(6 hours, 1 day or 3 days)" in text  # the card's buttons
    assert "shows when it's ready and how to join" in text
    # No automated-message line: whoever sends it adds their own.
    assert "🤖" not in text and "Claude" not in text and "automated" not in text

    one = invites.message_for(FRIEND, ["Minecraft"])
    assert one.startswith("Hi! I've set you up to run Minecraft on my game servers")
    assert "turn it on and off" in one


def test_join_names():
    assert invites.join_names(["A"]) == "A"
    assert invites.join_names(["A", "B"]) == "A and B"
    assert invites.join_names(["A", "B", "C"]) == "A, B and C"


async def test_message_names_every_game_the_address_runs(client_for, games, db):
    admin = await client_for(ADMIN)
    r = await admin.post("/api/admin/invite-message", json={"email": "Pal@Example.com"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["email"] == PAL
    assert body["games"] == ["ARK: Survival Ascended", "Minecraft"]
    assert "run ARK: Survival Ascended and Minecraft" in body["text"]
    assert "Go to https://games.markcheli.com and sign in" in body["text"]

    # A stored Google name greets them by first name.
    await client_for(PAL)
    (await db.scalar(select(User).where(User.email == PAL))).name = "Pat Example"
    await db.flush()
    r = await admin.post("/api/admin/invite-message", json={"email": PAL})
    assert r.json()["text"].startswith("Hi Pat!")


async def test_message_is_admin_only_and_for_managers_only(client_for, games):
    friend = await client_for(FRIEND)
    r = await friend.post("/api/admin/invite-message", json={"email": PAL})
    assert r.status_code == 403
    admin = await client_for(ADMIN)
    r = await admin.post("/api/admin/invite-message", json={"email": "nobody@example.com"})
    assert r.status_code == 404
    r = await admin.post("/api/admin/invite-message", json={"email": "not an email"})
    assert r.status_code == 422


async def test_adding_people_sends_no_email_and_reports_who_was_added(client_for, games, db, mail):
    admin = await client_for(ADMIN)
    r = await admin.put(
        "/api/admin/games/minecraft/managers", json={"emails": [FRIEND, PAL, "New@Example.com"]}
    )
    assert r.status_code == 200
    assert r.json()["added"] == ["new@example.com"]
    assert "invites" not in r.json()
    r = await admin.put(
        "/api/admin/games/minecraft/managers", json={"emails": [FRIEND, PAL, "new@example.com"]}
    )
    assert r.json()["added"] == []
    r = await admin.post(
        "/api/admin/games",
        json={
            "slug": "valheim",
            "display_name": "Valheim",
            "namespace": "valheim",
            "deployment": "valheim",
            "managers": [PAL],
        },
    )
    assert r.status_code == 201 and r.json()["added"] == [PAL]
    assert mail == []
    actions = list(await db.scalars(select(AuditLog.action)))
    assert not [a for a in actions if a.startswith("invite")]
    # The old resend endpoint is gone.
    r = await admin.post("/api/admin/games/minecraft/managers/invite", json={"email": PAL})
    assert r.status_code in (404, 405)
