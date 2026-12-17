"""The log panel: filtering and redaction, phases, and the endpoint's access and rate limits."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.services import gamelog
from app.services.kube import PodInfo

FRIEND = "friend@example.com"
STRANGER = "stranger@example.com"
NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)

# Real lines from the R630 (asa and minecraft pods, Dec 16-17 2026), plus hostile ones.
ARK_BOOT = "\n".join(
    [
        "493150K .......... .......... .......... .......... .......... 98% 31.2M 0s",
        "493200K .......... .......... .......... .......... .......... 99% 30.1M 0s",
        "2026-12-17 11:23:47 (52.6 MB/s) - '/tmp/GE-Proton10-17.tar.gz' saved [512176796/512176796]",
        "Download finished, comparing checksums...",
        "Start parameters: TheIsland_WP?listen?Port=7777?RCONPort=11520?RCONEnabled=True "
        "-WinLiveMaxPlayers=20 -PublicIPForEpic=203.0.113.66 ",
        "Starting the ARK: Survival Ascended dedicated server...",
        "fsync: up and running.",
    ]
)
MC_LINES = "\n".join(
    [
        "\x1b[39m[mc-image-helper] 23:03:53.240 INFO  : Downloaded /data/paper-26.3-277.jar",
        '[23:04:21 INFO]: Preparing level "world"',
        "[23:04:23 INFO]: RCON running on 0.0.0.0:25575",
        "[23:04:23 INFO]: Thread RCON Listener started",
        '[23:04:23 INFO]: Done (11.981s)! For help, type "help"',
        "[23:10:01 INFO]: UUID of player Steve is 069a79f4-44e9-4726-a5be-fca90e38aaf5",
        "[23:10:02 INFO]: Steve[/198.51.100.23:51234] logged in with entity id 312",
        "[23:10:05 INFO]: Alex issued server command: /op Steve",
        "[23:10:06 INFO]: Made Steve a server operator",
        "[23:10:07 INFO]: [Server] secret plans",
        "[23:10:09 INFO]: Steve joined the game",
    ]
)
HOSTILE = "\n".join(
    [
        "ServerAdminPassword=hunter2",
        "ASA_SERVER_PASSWORD is set",
        "export TOKEN=abc",
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig",
        "api_key=1234",
        "client from 2001:db8::1 and [2001:db8:85a3::8a2e:370:7334]:7777 connected",
        "contact someone@example.com about session 3f9a7c1e2b4d6f8a0c2e4a6b8d0f1a3c5e7b9d1f",
        "<script>alert(1)</script> stays as text",
    ]
)


def test_ark_boot_is_cleaned_and_rcon_and_ip_never_shown():
    lines = gamelog.filter_lines(ARK_BOOT)
    text = "\n".join(lines)
    assert lines[0] == "… downloading (99%)"  # progress bars collapse into one line
    assert "Starting the ARK: Survival Ascended dedicated server..." in lines
    assert "RCON" not in text and "11520" not in text and "203.0.113.66" not in text
    assert "Start parameters" not in text


def test_minecraft_players_ips_ids_and_commands_are_hidden():
    lines = gamelog.filter_lines(MC_LINES)
    text = "\n".join(lines)
    assert "[mc-image-helper] 23:03:53.240 INFO  : Downloaded /data/paper-26.3-277.jar" in lines
    assert "\x1b" not in text
    assert "rcon" not in text.lower()
    assert "198.51.100.23" not in text and "51234" not in text
    assert "[23:10:02 INFO]: Steve[/[ip hidden]] logged in with entity id 312" in lines
    assert "069a79f4" not in text and "[id hidden]" in text
    assert "issued server command" not in text and "server operator" not in text
    assert "secret plans" not in text
    assert "[23:10:09 INFO]: Steve joined the game" in lines


def test_hostile_lines():
    lines = gamelog.filter_lines(HOSTILE)
    text = "\n".join(lines)
    for leaked in ("hunter2", "PASSWORD", "TOKEN", "eyJ", "api_key", "2001:db8", "someone@"):
        assert leaked not in text
    assert "[ip hidden]" in text and "[email hidden]" in text and "[hidden]" in text
    # Kept as text: the UI escapes it.
    assert "<script>alert(1)</script> stays as text" in lines


def test_tail_is_capped_and_lines_are_cut():
    raw = "\n".join(f"line {i}" for i in range(500)) + "\n" + "x" * 1000
    lines = gamelog.filter_lines(raw)
    assert len(lines) == gamelog.MAX_LINES
    assert lines[-2] == "line 499"
    assert len(lines[-1]) == gamelog.MAX_LINE_CHARS and lines[-1].endswith("…")


def test_markers():
    assert gamelog.log_marker(ARK_BOOT) == gamelog.LOADING
    assert gamelog.log_marker(MC_LINES) == gamelog.READY
    assert gamelog.log_marker("493150K .......... 98% 31.2M 0s") == gamelog.UPDATING
    assert gamelog.log_marker("preStop: world saved (...), stopping the server") == (
        gamelog.STOPPING
    )
    assert gamelog.log_marker('Server: "Cheli\'s Ark Server" has successfully started!') == (
        gamelog.READY
    )
    assert gamelog.log_marker("nothing to see") is None


def pod(**kw) -> PodInfo:
    base = dict(name="p1", container="c", phase="Running", ready=False, restarts=0)
    return PodInfo(**{**base, **kw})


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        (dict(deployment_phase="unknown", wants_running=True, pod=None), gamelog.UNKNOWN),
        (dict(deployment_phase="off", wants_running=False, pod=None), gamelog.STOPPED),
        (dict(deployment_phase="stopping", wants_running=False, pod=pod()), gamelog.STOPPING),
        (dict(deployment_phase="starting", wants_running=True, pod=None), gamelog.STARTING),
        (
            dict(
                deployment_phase="starting",
                wants_running=True,
                pod=pod(phase="Pending", waiting_reason="ContainerCreating"),
            ),
            gamelog.STARTING,
        ),
        (
            dict(deployment_phase="starting", wants_running=True, pod=pod(), marker="updating"),
            gamelog.UPDATING,
        ),
        (
            dict(
                deployment_phase="starting", wants_running=True, pod=pod(), marker="loading_world"
            ),
            gamelog.LOADING,
        ),
        # Pod Ready (port open) but no "started" line yet: ARK is still loading the world.
        (
            dict(
                deployment_phase="running",
                wants_running=True,
                pod=pod(ready=True, started_at=NOW - timedelta(minutes=2)),
            ),
            gamelog.LOADING,
        ),
        (
            dict(
                deployment_phase="running", wants_running=True, pod=pod(ready=True), marker="ready"
            ),
            gamelog.READY,
        ),
        (
            dict(
                deployment_phase="running", wants_running=True, pod=pod(ready=True), ready_seen=True
            ),
            gamelog.READY,
        ),
        # ARK: port open for 2+ minutes (its log never says "started"): ready.
        (
            dict(
                deployment_phase="running",
                wants_running=True,
                pod=pod(ready=True, ready_since=NOW - timedelta(minutes=2)),
                marker="loading_world",
            ),
            gamelog.READY,
        ),
        (
            dict(
                deployment_phase="running",
                wants_running=True,
                pod=pod(ready=True, ready_since=NOW - timedelta(seconds=60)),
                marker="loading_world",
            ),
            gamelog.LOADING,
        ),
        # Long past its start time with the port open: ready even if the line scrolled away.
        (
            dict(
                deployment_phase="running",
                wants_running=True,
                pod=pod(ready=True, started_at=NOW - timedelta(minutes=30)),
            ),
            gamelog.READY,
        ),
        (
            dict(
                deployment_phase="starting",
                wants_running=True,
                pod=pod(waiting_reason="CrashLoopBackOff", restarts=3, last_exit_code=1),
            ),
            gamelog.CRASHED,
        ),
        (
            dict(
                deployment_phase="starting",
                wants_running=True,
                pod=pod(restarts=1, last_exit_code=137, last_exit_reason="OOMKilled"),
            ),
            gamelog.CRASHED,
        ),
    ],
)
def test_phases(kwargs, expected):
    args = dict(marker=None, ready_seen=False, typical_start_minutes=10, now=NOW) | kwargs
    ph = gamelog.game_phase(**args)
    assert ph.key == expected
    assert ph.label == gamelog.LABELS[expected] and ph.detail


def test_crash_detail_says_why():
    ph = gamelog.game_phase(
        deployment_phase="starting",
        wants_running=True,
        pod=pod(restarts=2, last_exit_code=137, last_exit_reason="OOMKilled"),
        marker=None,
        ready_seen=False,
        typical_start_minutes=3,
        now=NOW,
    )
    assert "OOMKilled" in ph.detail and "restarted 2 times" in ph.detail


@pytest.fixture
async def mc(make_game, kube):
    game = await make_game("minecraft", managers=[FRIEND])
    kube.add("minecraft", "minecraft", replicas=1)
    kube.pods["minecraft"] = [pod(name="mc-1", ready=True)]
    kube.logs[("minecraft", "mc-1")] = MC_LINES
    return game


async def test_endpoint_for_a_manager(client_for, mc, kube):
    c = await client_for(FRIEND)
    r = await c.get("/api/games/minecraft/logs")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["phase"]["key"] == "ready" and body["phase"]["label"] == "Ready to join"
    assert "[23:10:09 INFO]: Steve joined the game" in body["lines"]
    assert "198.51.100.23" not in r.text and "RCON" not in r.text
    assert ("list_pods", "minecraft", "app.kubernetes.io/name=minecraft") in kube.calls


async def test_endpoint_hides_the_game_from_others(client_for, mc):
    assert (await (await client_for(STRANGER)).get("/api/games/minecraft/logs")).status_code == 404
    assert (await (await client_for(None)).get("/api/games/minecraft/logs")).status_code == 401


async def test_ready_is_remembered_after_the_line_scrolls_out(client_for, mc, kube):
    from app.services import logview

    c = await client_for(FRIEND)
    assert (await c.get("/api/games/minecraft/logs")).json()["phase"]["key"] == "ready"
    kube.logs[("minecraft", "mc-1")] = "[23:30:00 INFO]: Steve left the game"
    logview._cache.clear()
    assert (await c.get("/api/games/minecraft/logs")).json()["phase"]["key"] == "ready"


async def test_endpoint_caches_reads_for_a_few_seconds(client_for, mc, kube):
    c = await client_for(FRIEND)
    for _ in range(3):
        assert (await c.get("/api/games/minecraft/logs")).status_code == 200
    assert len([x for x in kube.calls if x[0] == "read_log"]) == 1


async def test_endpoint_is_rate_limited_per_user(client_for, mc):
    from app.routers import games

    c = await client_for(FRIEND)
    for _ in range(games.LOG_LIMIT_PER_USER.limit):
        assert (await c.get("/api/games/minecraft/logs")).status_code == 200
    r = await c.get("/api/games/minecraft/logs")
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


async def test_no_permission_to_read_pods_degrades_gracefully(client_for, mc, kube):
    kube.fail_logs.add("minecraft")
    body = (await (await client_for(FRIEND)).get("/api/games/minecraft/logs")).json()
    assert body["lines"] == [] and "can't" in body["note"]
    # No pod reading: the Deployment (running, 1 ready) decides.
    assert body["phase"]["key"] == "ready"


async def test_off_game_reads_no_pods(client_for, make_game, kube):
    await make_game("ark", namespace="asa", deployment="asa", managers=[FRIEND])
    kube.add("asa", "asa", replicas=0)
    body = (await (await client_for(FRIEND)).get("/api/games/ark/logs")).json()
    assert body["phase"]["key"] == "stopped" and body["lines"] == []
    assert not [x for x in kube.calls if x[0] in ("list_pods", "read_log")]
