"""Join instructions: the address split, placeholders, who sees them, and the admin edit."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.views import join_json, split_address

ADMIN = "admin@example.com"
FRIEND = "friend@example.com"
STRANGER = "stranger@example.com"


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("minecraft.example.com:25565", ("minecraft.example.com", "25565")),
        ("ark.example.com", ("ark.example.com", "")),
        ("  10.0.0.5:7777 ", ("10.0.0.5", "7777")),
        ("host:abc", ("host:abc", "")),
        ("", ("", "")),
    ],
)
def test_split_address(address, expected):
    assert split_address(address) == expected


def test_join_json_fills_placeholders_and_skips_blank_lines():
    game = SimpleNamespace(
        connect_info="mc.example.com:25565",
        join_steps="Add Server\n\n  Address: {host} (port {port})  \nOr paste {address}\nKeep {other}",
    )
    assert join_json(game) == {
        "address": "mc.example.com:25565",
        "host": "mc.example.com",
        "port": "25565",
        "steps": [
            "Add Server",
            "Address: mc.example.com (port 25565)",
            "Or paste mc.example.com:25565",
            "Keep {other}",
        ],
    }


async def test_managers_see_the_join_panel_others_do_not(client_for, make_game, kube):
    game = await make_game("minecraft", managers=[FRIEND])
    game.join_steps = "Join {host}"
    kube.add("minecraft", "minecraft", replicas=0)

    friend = await client_for(FRIEND)
    [g] = (await friend.get("/api/games")).json()
    assert g["join"]["steps"] == ["Join minecraft.example.com"]

    stranger = await client_for(STRANGER)
    assert (await stranger.get("/api/games")).json() == []
    assert (await stranger.get("/api/games/minecraft")).status_code == 404

    # The public monitor endpoint never carries the address or the steps.
    anon = await client_for(None)
    body = (await anon.get("/api/status/minecraft")).json()
    assert "join" not in body and "connect_info" not in body
    assert "example.com" not in str(body)


async def test_admin_edits_join_steps_and_it_is_audited(client_for, make_game, kube):
    await make_game("ark", namespace="asa", deployment="asa")
    admin = await client_for(ADMIN)
    r = await admin.patch(
        "/api/admin/games/ark",
        json={"connect_info": "ark.example.com:7777", "join_steps": "Search {host}"},
    )
    assert r.status_code == 200
    assert r.json()["join_steps"] == "Search {host}"
    audit = (await admin.get("/api/admin/audit?game=ark")).json()
    assert {a["action"] for a in audit} >= {"edit_join_steps", "edit_connect_info"}

    too_long = await admin.patch("/api/admin/games/ark", json={"join_steps": "x" * 2001})
    assert too_long.status_code == 422

    friend = await client_for(FRIEND)
    r = await friend.patch("/api/admin/games/ark", json={"join_steps": "nope"})
    assert r.status_code == 403
