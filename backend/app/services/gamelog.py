"""The log panel: a short, filtered tail of a game server's log, and a plain-words phase.

Everything here is pure (no cluster, no database) so it is easy to test.

Filtering (filter_lines) runs on the server, before any line leaves the portal:
- dropped: lines that mention secrets or remote control (password, token, secret, RCON, API
  keys, credentials, "admin"), console commands players or admins ran and their output, the
  ARK start-up parameters (they hold the RCON port and the home IP), and download progress
  bars (collapsed to one "downloading" line);
- redacted in what is kept: IP addresses (v4 and v6, with any port), email addresses, UUIDs
  (player ids) and long token-like strings;
- cleaned: ANSI colour codes and other control characters removed, lines cut to 300 chars.
The UI still treats every line as untrusted text (Vue escapes it).

The phase (game_phase) comes from the Deployment, the pod's status and markers in the raw log
(only the fixed phase label leaves this module, never the matched text).
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.services.kube import PodInfo

MAX_LINES = 100
MAX_LINE_CHARS = 300

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
# wget/curl progress: "493150K .......... ...... 98% 31.2M 0s"
_PROGRESS = re.compile(r"^\s*\d+K[ .]+(\d{1,3})%")
_PERCENT = re.compile(r"(\d{1,3})%")

# A line with any of these is dropped whole: it could carry a secret, or it is remote-control
# or console-command traffic that friends have no reason to see.
_DROP = re.compile(
    r"pass(word|wd|phrase)?\b|passwd|secret|token|api[_-]?key|credential|bearer|"
    r"authori[sz]|private[_ -]?key|\brcon\b|rcon[a-z]*|\badmin|"
    r"issued server command|\bcommand\b.*\bexecuted\b|start parameters|publicipforepic|"
    r"server operator|\bde-?opped\b|\[server\]|cheat ",
    re.IGNORECASE,
)

# Candidates only; each is checked with the ipaddress module, so times like 23:10:09 stay.
_IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?(?![\w.])")
_IPV6 = re.compile(
    r"\[?(?<![\w:.])[0-9A-Fa-f:]*:[0-9A-Fa-f:]*:[0-9A-Fa-f:.]*(?:%\w+)?\]?(?::\d{1,5})?"
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_UUID = re.compile(r"\b[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}\b", re.I)
# 32+ characters of base64/hex-ish text with at least one digit: keys, hashes, session ids.
_TOKENISH = re.compile(r"\b(?=[A-Za-z0-9+/_=-]*\d)[A-Za-z0-9+/_=-]{32,}\b")

REDACTED_IP = "[ip hidden]"


def clean(line: str) -> str:
    line = _ANSI.sub("", line)
    return _CONTROL.sub("", line).rstrip()


def _ipv4(m: re.Match[str]) -> str:
    text = m.group(0)
    try:
        addr = ipaddress.IPv4Address(text.split(":")[0])
    except ValueError:
        return text
    return text if addr.is_unspecified else REDACTED_IP


def _ipv6(m: re.Match[str]) -> str:
    text = m.group(0)
    core = text[1:] if text.startswith("[") else text
    core = core.split("]")[0].split("%")[0]
    try:
        ipaddress.IPv6Address(core)
    except ValueError:
        return text
    return REDACTED_IP


def redact(line: str) -> str:
    line = _EMAIL.sub("[email hidden]", line)
    line = _IPV6.sub(_ipv6, line)
    line = _IPV4.sub(_ipv4, line)
    line = _UUID.sub("[id hidden]", line)
    return _TOKENISH.sub("[hidden]", line)


def filter_lines(raw: str, limit: int = MAX_LINES) -> list[str]:
    """The last `limit` lines that are safe to show, cleaned and redacted."""
    out: list[str] = []
    progress_at: int | None = None  # index in `out` of the current "downloading" line
    for raw_line in raw.splitlines():
        line = clean(raw_line)
        if not line.strip():
            continue
        m = _PROGRESS.match(line)
        if m:
            text = f"… downloading ({m.group(1)}%)"
            if progress_at is not None and progress_at == len(out) - 1:
                out[progress_at] = text
            else:
                out.append(text)
                progress_at = len(out) - 1
            continue
        if _DROP.search(line):
            continue
        line = redact(line)
        if len(line) > MAX_LINE_CHARS:
            line = line[: MAX_LINE_CHARS - 1] + "…"
        out.append(line)
    return out[-limit:]


# ---- phases ----

STOPPED = "stopped"
STARTING = "starting"
UPDATING = "updating"
LOADING = "loading_world"
READY = "ready"
STOPPING = "stopping"
CRASHED = "crashed"
UNKNOWN = "unknown"

LABELS = {
    STOPPED: "Stopped",
    STARTING: "Starting up",
    UPDATING: "Downloading updates",
    LOADING: "Loading the world",
    READY: "Ready to join",
    STOPPING: "Saving and stopping",
    CRASHED: "Crashed",
    UNKNOWN: "Can't tell",
}

# Markers in the raw log, newest wins. ARK (asa-linux-server) and Minecraft (itzg, Paper)
# lines as seen on the R630 in December 2026; a new game falls back to the pod status.
_MARKERS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"has successfully started|Done \(\d+(\.\d+)?s\)! For help", re.I), READY),
    (
        re.compile(
            r"Starting the ARK|Preparing level|Starting minecraft server|Loading Paper|"
            r"Starting org\.bukkit|\[init\] Starting the Minecraft server",
            re.I,
        ),
        LOADING,
    ),
    (
        re.compile(
            r"steamcmd|Update state|Downloading|Downloaded|download finished|"
            r"comparing checksums|Resolving type|Copying any plugins|^\s*\d+K[ .]+\d{1,3}%",
            re.I,
        ),
        UPDATING,
    ),
    (re.compile(r"preStop:|Stopping server|Stopping the server|Saving worlds", re.I), STOPPING),
]

READY_AFTER_PORT = timedelta(minutes=2)

_CRASH_WAITING = {
    "CrashLoopBackOff",
    "Error",
    "ImagePullBackOff",
    "ErrImagePull",
    "CreateContainerConfigError",
    "CreateContainerError",
    "RunContainerError",
}


def log_marker(raw: str) -> str | None:
    """The phase the newest marker line in the log points to, if any."""
    for line in reversed(raw.splitlines()):
        line = clean(line)
        for pattern, phase in _MARKERS:
            if pattern.search(line):
                return phase
    return None


@dataclass(frozen=True)
class Phase:
    key: str
    label: str
    detail: str


def _phase(key: str, detail: str) -> Phase:
    return Phase(key, LABELS[key], detail)


def game_phase(
    *,
    deployment_phase: str,
    wants_running: bool,
    pod: PodInfo | None,
    marker: str | None,
    ready_seen: bool,
    typical_start_minutes: int,
    now: datetime,
) -> Phase:
    """One plain-words phase for the card, from the cluster's view and the log markers."""
    if deployment_phase == "unknown":
        return _phase(UNKNOWN, "The portal can't read the server right now.")
    if pod is not None and (
        pod.waiting_reason in _CRASH_WAITING
        or pod.phase == "Failed"
        or (pod.restarts > 0 and not pod.ready and pod.last_exit_code not in (None, 0))
    ):
        why = pod.last_exit_reason or pod.waiting_reason or "it exited"
        times = f", restarted {pod.restarts} time{'s' if pod.restarts != 1 else ''}"
        return _phase(
            CRASHED,
            f"The server stopped unexpectedly ({why}{times if pod.restarts else ''}). "
            "Kubernetes keeps retrying; if it doesn't recover, use Report an issue.",
        )
    if deployment_phase == "off":
        return _phase(STOPPED, "Off. Turn it on to play.")
    if deployment_phase == "stopping" or (pod is not None and pod.deleting):
        return _phase(STOPPING, "Saving the world, then shutting down.")
    if pod is None:
        # No pod reading (none yet, or the pod list couldn't be read): the Deployment decides.
        if deployment_phase == "running":
            return _phase(READY, "The server reports it is up.")
        return _phase(STARTING, "Waiting for the server to be scheduled.")
    if pod.waiting_reason in ("ContainerCreating", "PodInitializing") or pod.phase == "Pending":
        return _phase(STARTING, "Getting the server container ready.")

    if marker == STOPPING:
        return _phase(STOPPING, "The server is saving and shutting down.")
    if ready_seen or marker == READY:
        return _phase(READY, "The server is up. Join now.")
    # ARK's container log never says it finished starting (that line only goes to its own log
    # file; checked on the R630 on Dec 17): the pod is Ready once the game port is bound, and
    # players could join ~100 s after that (measured Dec 16). So: Ready for READY_AFTER_PORT,
    # or a pod running far past its usual start time, counts as ready.
    if pod.ready and (
        (pod.ready_since is not None and now - pod.ready_since >= READY_AFTER_PORT)
        or (
            pod.started_at is not None
            and now - pod.started_at > timedelta(minutes=typical_start_minutes * 2)
        )
    ):
        return _phase(READY, "The server is up. Join now.")
    if marker == UPDATING:
        return _phase(UPDATING, "Checking for and downloading game updates.")
    if pod.ready:
        return _phase(
            LOADING, "The game port is open; the world finishes loading in a minute or two."
        )
    if marker == LOADING:
        return _phase(LOADING, "The server is starting and loading the world.")
    return _phase(STARTING, "The server process is starting.")
