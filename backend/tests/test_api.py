"""The HTTP API: who sees and can change what, the buttons, admin, status and health."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog
from app.services import desired

ADMIN = "admin@example.com"
FRIEND = "friend@example.com"
STRANGER = "stranger@example.com"


@pytest.fixture
async def two_games(make_game, kube):
    ark = await make_game("ark", namespace="asa", deployment="asa", start_minutes=10)
    mc = await make_game("minecraft", managers=[FRIEND])
    kube.add("asa", "asa", replicas=0)
    kube.add("minecraft", "minecraft", replicas=0)
    return ark, mc


async def test_health(client_for):
    c = await client_for(None)
    r = await c.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


async def test_signed_out_gets_401(client_for, two_games):
    c = await client_for(None)
    assert (await c.get("/api/games")).status_code == 401
    assert (await c.get("/api/me")).status_code == 401
    r = await c.post("/api/games/minecraft/actions", json={"action": "always_on"})
    assert r.status_code == 401


async def test_unknown_email_signs_in_but_sees_nothing(client_for, two_games):
    c = await client_for(STRANGER)
    me = (await c.get("/api/me")).json()
    assert me["email"] == STRANGER and me["is_super_admin"] is False
    assert (await c.get("/api/games")).json() == []
    assert (await c.get("/api/games/minecraft")).status_code == 404
    r = await c.post("/api/games/minecraft/actions", json={"action": "always_on"})
    assert r.status_code == 404
    assert (await c.get("/api/admin/games")).status_code == 403
    assert (await c.get("/api/admin/audit")).status_code == 403


async def test_manager_sees_and_runs_only_their_game(client_for, two_games):
    c = await client_for(FRIEND.upper())  # emails match case-insensitively
    games = (await c.get("/api/games")).json()
    assert [g["slug"] for g in games] == ["minecraft"]
    g = games[0]
    assert g["status"] == "off" and g["desired"]["mode"] == "off"
    assert g["connect_info"] == "minecraft.example.com"
    assert g["started_at"] is None  # never scaled up yet

    r = await c.post("/api/games/minecraft/actions", json={"action": "on_for", "hours": 6})
    assert r.status_code == 200
    assert r.json()["desired"]["mode"] == "on_until"
    assert 6 * 3600 - 5 <= r.json()["desired"]["seconds_left"] <= 6 * 3600

    r = await c.post("/api/games/ark/actions", json={"action": "on_for", "hours": 6})
    assert r.status_code == 404
    assert (await c.get("/api/admin/games")).status_code == 403


async def test_manager_may_set_always_on(client_for, two_games, db):
    _, mc = two_games
    c = await client_for(FRIEND)
    r = await c.post("/api/games/minecraft/actions", json={"action": "always_on"})
    assert r.status_code == 200 and r.json()["desired"]["mode"] == "always_on"
    entry = await db.scalar(select(AuditLog).where(AuditLog.action == "always_on"))
    assert (entry.actor, entry.game_slug, entry.from_value, entry.to_value) == (
        FRIEND,
        "minecraft",
        "off",
        "always on",
    )


async def test_button_sequence(client_for, two_games, db):
    _, mc = two_games
    c = await client_for(FRIEND)

    async def act(action, hours=None):
        body = {"action": action} | ({"hours": hours} if hours is not None else {})
        return await c.post("/api/games/minecraft/actions", json=body)

    assert (await act("off_after", 2)).status_code == 409  # it's off
    assert (await act("extend", 2)).status_code == 409
    r = await act("on_for", 24)
    until = datetime.fromisoformat(r.json()["desired"]["until"])
    r = await act("extend", 72)
    assert datetime.fromisoformat(r.json()["desired"]["until"]) - until == timedelta(hours=72)
    r = await act("always_on")
    assert r.json()["desired"]["until"] is None
    r = await act("off_after", 1.5)
    assert r.json()["desired"]["mode"] == "on_until"
    r = await act("off_now")
    assert r.json()["desired"]["mode"] == "off"
    assert (await act("on_for", 0)).status_code == 422
    assert (await act("on_for", 24 * 31)).status_code == 422
    assert (await act("explode")).status_code == 422

    rows = list(await db.scalars(select(AuditLog.action).where(AuditLog.game_slug == "minecraft")))
    assert rows == ["on_for", "extend", "always_on", "off_after", "off_now"]


async def test_super_admin_sees_everything(client_for, two_games):
    c = await client_for("BOSS@example.com")
    assert (await c.get("/api/me")).json()["is_super_admin"] is True
    slugs = [g["slug"] for g in (await c.get("/api/games")).json()]
    assert sorted(slugs) == ["ark", "minecraft"]
    r = await c.post("/api/games/ark/actions", json={"action": "always_on"})
    assert r.status_code == 200


async def test_only_super_admins_see_who_can_run_each_game(client_for, two_games, db):
    from app.models import User, utcnow

    signed_in_at = utcnow() - timedelta(hours=3)
    c = await client_for(FRIEND)
    friend = await db.scalar(select(User).where(User.email == FRIEND))
    friend.last_login_at = signed_in_at
    await db.flush()

    # A manager sees their game, but not who else is on its list.
    assert all("people" not in g for g in (await c.get("/api/games")).json())
    assert "people" not in (await c.get("/api/games/minecraft")).json()

    admin = await client_for(ADMIN)
    await admin.put(
        "/api/admin/games/minecraft/managers", json={"emails": [FRIEND, "new@example.com"]}
    )
    games = {g["slug"]: g for g in (await admin.get("/api/games")).json()}
    assert games["ark"]["people"] == []
    people = games["minecraft"]["people"]
    assert [p["email"] for p in people] == [FRIEND, "new@example.com"]
    assert datetime.fromisoformat(people[0]["last_login_at"]) == signed_in_at
    assert people[1]["last_login_at"] is None  # hasn't signed in yet
    one = (await admin.get("/api/games/minecraft")).json()
    assert one["people"] == people


async def test_admin_adds_a_game_and_edits_managers(client_for, two_games, kube):
    admin = await client_for(ADMIN)
    r = await admin.post(
        "/api/admin/games",
        json={
            "slug": "valheim",
            "display_name": "Valheim",
            "namespace": "valheim",
            "deployment": "valheim",
            "connect_info": "valheim.example.com:2456",
            "typical_start_minutes": 4,
            "managers": ["Pal@Example.com"],
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["managers"] == ["pal@example.com"]
    kube.add("valheim", "valheim", replicas=0)

    pal = await client_for("pal@example.com")
    games = (await pal.get("/api/games")).json()
    assert [g["slug"] for g in games] == ["valheim"]
    assert games[0]["desired"]["mode"] == "off"  # new games start off

    r = await admin.put(
        "/api/admin/games/valheim/managers", json={"emails": [FRIEND, "pal@example.com"]}
    )
    assert r.json()["managers"] == [FRIEND, "pal@example.com"]
    r = await admin.put("/api/admin/games/valheim/managers", json={"emails": [FRIEND]})
    assert r.json()["managers"] == [FRIEND]
    assert (await pal.get("/api/games")).json() == []

    r = await admin.patch(
        "/api/admin/games/valheim", json={"connect_info": "new.example.com", "namespace": "BAD!"}
    )
    assert r.status_code == 422
    r = await admin.patch("/api/admin/games/valheim", json={"connect_info": "new.example.com"})
    assert r.json()["connect_info"] == "new.example.com"

    audit = (await admin.get("/api/admin/audit?game=valheim")).json()
    actions = [a["action"] for a in audit]
    # No invite email any more: only the list changes are audited.
    assert actions[:3] == ["edit_connect_info", "managers", "managers"]
    assert not [a for a in actions if a.startswith("invite")]
    assert "game_added" in actions
    assert (await admin.post("/api/admin/games", json={})).status_code == 422


async def test_admin_cannot_duplicate_a_slug(client_for, two_games):
    admin = await client_for(ADMIN)
    r = await admin.post(
        "/api/admin/games",
        json={"slug": "ark", "display_name": "x", "namespace": "x", "deployment": "x"},
    )
    assert r.status_code == 409


async def test_status_endpoint(client_for, two_games, kube, db):
    ark, _ = two_games
    c = await client_for(None)  # no sign-in needed
    r = await c.get("/api/status/ark")
    assert r.status_code == 200
    body = r.json()
    assert body["healthy"] and body["desired"]["mode"] == "off" and body["actual"] == "off"
    assert "set_by" not in body["desired"]

    # ARK running although it should be off, for a long time: unhealthy.
    await desired.set_state(
        db,
        ark,
        desired.Target(desired.OFF),
        "x",
        "test",
        previous=None,
        now=datetime.now().astimezone() - timedelta(hours=1),
    )
    kube.deployments[("asa", "asa")].spec_replicas = 1
    kube.settle("asa", "asa")
    r = await c.get("/api/status/ark")
    assert r.status_code == 503 and r.json()["actual"] == "running"

    kube.fail_reads.add(("asa", "asa"))
    r = await c.get("/api/status/ark")
    assert r.status_code == 503 and r.json()["actual"] == "unknown"

    assert (await c.get("/api/status/nope")).status_code == 404


async def test_status_starting_after_turn_on(client_for, two_games, kube):
    friend = await client_for(FRIEND)
    await friend.post("/api/games/minecraft/actions", json={"action": "on_for", "hours": 6})
    kube.deployments[("minecraft", "minecraft")].spec_replicas = 1  # scaled, not ready yet
    r = await (await client_for(None)).get("/api/status/minecraft")
    assert r.status_code == 200 and r.json()["actual"] == "starting"


async def test_logout_revokes_the_session(client_for, two_games):
    c = await client_for(FRIEND)
    cookie = c.cookies.get("session")
    assert (await c.post("/api/auth/logout")).status_code == 204
    c.cookies.set("session", cookie)
    assert (await c.get("/api/me")).status_code == 401


async def test_auth_config_without_google(client_for):
    c = await client_for(None)
    assert (await c.get("/api/auth/config")).json() == {"google_configured": False}
    assert (await c.get("/api/auth/google/login")).status_code == 503


async def test_google_login_shows_the_account_chooser_only_when_asked(client_for, monkeypatch):
    from starlette.responses import RedirectResponse

    from app.routers import auth

    calls = []

    class FakeGoogle:
        async def authorize_redirect(self, request, redirect_uri, **kwargs):
            calls.append(kwargs)
            return RedirectResponse("https://accounts.google.com/o/oauth2/auth")

    class FakeOAuth:
        google = FakeGoogle()

    monkeypatch.setattr(auth, "oauth_client", lambda: FakeOAuth())
    c = await client_for(None)
    assert (await c.get("/api/auth/google/login")).status_code == 307
    assert (await c.get("/api/auth/google/login?choose=1")).status_code == 307
    assert calls == [{}, {"prompt": "select_account"}]


async def test_admin_users_list(client_for):
    admin = await client_for(ADMIN)
    await client_for(FRIEND)
    emails = [u["email"] for u in (await admin.get("/api/admin/users")).json()]
    assert ADMIN in emails and FRIEND in emails


async def test_games_say_when_the_last_start_began(client_for, two_games, db):
    from app.models import utcnow

    _, mc = two_games
    mc.last_scaled_up_at = utcnow() - timedelta(minutes=4)
    await db.flush()
    c = await client_for(FRIEND)
    g = (await c.get("/api/games/minecraft")).json()
    assert datetime.fromisoformat(g["started_at"]) == mc.last_scaled_up_at


async def test_who_changed_it_shows_a_first_name_not_the_address(client_for, two_games, db):
    from app.models import User

    _, mc = two_games
    pal = "pal.person@example.com"
    await (await client_for(ADMIN)).put(
        "/api/admin/games/minecraft/managers", json={"emails": [FRIEND, pal]}
    )
    p = await client_for(pal)
    (await db.scalar(select(User).where(User.email == pal))).name = "Pat Example"
    await db.flush()
    await p.post("/api/games/minecraft/actions", json={"action": "always_on"})

    # Another manager sees the first name, never the address.
    friend = await client_for(FRIEND)
    for g in [
        (await friend.get("/api/games")).json()[0],
        (await friend.get("/api/games/minecraft")).json(),
    ]:
        assert g["desired"]["set_by"] is None
        assert g["desired"]["set_by_name"] == "Pat"
        assert pal not in str(g)
    r = await friend.post("/api/games/minecraft/actions", json={"action": "off_after", "hours": 2})
    assert r.json()["desired"]["set_by"] == FRIEND  # their own address, in their own browser

    # No stored name: the part before the @.
    await p.post("/api/games/minecraft/actions", json={"action": "always_on"})
    (await db.scalar(select(User).where(User.email == pal))).name = None
    await db.flush()
    g = (await friend.get("/api/games/minecraft")).json()
    assert (g["desired"]["set_by"], g["desired"]["set_by_name"]) == (None, "pal.person")

    # Admins still see the full address.
    g = (await (await client_for("boss@example.com")).get("/api/games/minecraft")).json()
    assert g["desired"]["set_by"] == pal


def test_person_label():
    from app.services.views import person_label

    assert person_label("jake@example.com", "Jake Jones") == "Jake"
    assert person_label("jake@example.com", "  ") == "jake"
    assert person_label("jake@example.com") == "jake"
    assert person_label("system") == "system"
    assert person_label(None) is None
