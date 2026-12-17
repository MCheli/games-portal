"""The only Kubernetes calls the portal makes, all in a game's own namespace:

- GET  apps/v1 deployments/<name>        (live status for the UI and /api/status)
- GET  apps/v1 deployments/<name>/scale  (the reconciler's current replica count)
- PATCH apps/v1 deployments/<name>/scale (set replicas to 0 or 1)
- LIST v1 pods with the Deployment's own label selector (the game's pod, for the log panel)
- GET  v1 pods/<pod>/log, a capped tail (the log panel; filtered before anyone sees it)

Nothing else is read or written: no exec, no Secrets, nothing cluster-wide. The calls are synchronous (the official
client); callers run them in a thread (asyncio.to_thread).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.config import settings

logger = logging.getLogger("games.kube")


class KubeError(RuntimeError):
    """The cluster couldn't be reached or refused a call. The message holds no secrets."""


@dataclass(frozen=True)
class DeploymentStatus:
    spec_replicas: int
    replicas: int  # pods the Deployment currently has (not counting terminating ones)
    ready_replicas: int
    terminating_replicas: int = 0
    # The Deployment's spec.selector.matchLabels: how its pods are found for the log panel.
    selector: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class PodInfo:
    """What the log panel needs about one of the game's pods (no spec, env or volumes)."""

    name: str
    container: str
    phase: str  # Pending, Running, Succeeded, Failed, Unknown
    ready: bool
    restarts: int
    deleting: bool = False
    started_at: datetime | None = None
    waiting_reason: str | None = None  # e.g. ContainerCreating, CrashLoopBackOff
    last_exit_code: int | None = None  # the previous run's exit code, after a restart
    last_exit_reason: str | None = None  # e.g. Error, OOMKilled
    ready_since: datetime | None = None  # when the pod last became Ready (game port open)


# The log tail read from the cluster: enough lines to find the phase markers, capped in bytes
# so a burst of long lines can't make one request large.
LOG_TAIL_LINES = 400
LOG_LIMIT_BYTES = 256 * 1024


class KubeClient(Protocol):
    def get_deployment(self, namespace: str, name: str) -> DeploymentStatus: ...

    def get_scale(self, namespace: str, name: str) -> int: ...

    def set_scale(self, namespace: str, name: str, replicas: int) -> None: ...

    def list_pods(self, namespace: str, selector: dict[str, str]) -> list[PodInfo]: ...

    def read_log(self, namespace: str, pod: str, container: str) -> str: ...


def selector_string(selector: dict[str, str]) -> str:
    return ",".join(f"{k}={v}" for k, v in sorted(selector.items()))


def _pod_info(pod) -> PodInfo:
    spec_containers = pod.spec.containers if pod.spec and pod.spec.containers else []
    container = spec_containers[0].name if spec_containers else ""
    statuses = (pod.status.container_statuses or []) if pod.status else []
    cs = next((c for c in statuses if c.name == container), statuses[0] if statuses else None)
    waiting = cs.state.waiting if cs is not None and cs.state is not None else None
    running = cs.state.running if cs is not None and cs.state is not None else None
    last = (
        cs.last_state.terminated
        if cs is not None and cs.last_state is not None and cs.last_state.terminated
        else None
    )
    conditions = (pod.status.conditions or []) if pod.status else []
    ready_cond = next((c for c in conditions if c.type == "Ready" and c.status == "True"), None)
    return PodInfo(
        name=pod.metadata.name,
        container=container,
        phase=(pod.status.phase if pod.status else None) or "Unknown",
        ready=bool(cs.ready) if cs is not None else False,
        restarts=(cs.restart_count or 0) if cs is not None else 0,
        deleting=pod.metadata.deletion_timestamp is not None,
        started_at=running.started_at if running is not None else None,
        waiting_reason=waiting.reason if waiting is not None else None,
        last_exit_code=last.exit_code if last is not None else None,
        last_exit_reason=last.reason if last is not None else None,
        ready_since=ready_cond.last_transition_time if ready_cond is not None else None,
    )


class RealKubeClient:
    """kubernetes.client against the in-cluster service account (or a kubeconfig in dev)."""

    def __init__(self, mode: str, timeout: float):
        self._mode = mode
        self._timeout = timeout
        self._api = None
        self._core = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._api is None:
                from kubernetes import client, config

                try:
                    if self._mode == "kubeconfig":
                        config.load_kube_config()
                    else:
                        config.load_incluster_config()
                except Exception as exc:  # noqa: BLE001 - ConfigException and file errors
                    raise KubeError(
                        f"Kubernetes config not available: {type(exc).__name__}"
                    ) from None
                self._api = client.AppsV1Api()
                self._core = client.CoreV1Api()

    def _apps(self):
        self._load()
        return self._api

    def _core_api(self):
        self._load()
        return self._core

    def _call(self, what: str, fn, *args, **kwargs):
        from kubernetes.client.exceptions import ApiException

        try:
            return fn(*args, _request_timeout=self._timeout, **kwargs)
        except ApiException as exc:
            raise KubeError(f"{what}: HTTP {exc.status} {exc.reason}") from None
        except Exception as exc:  # noqa: BLE001 - urllib3 connection errors and the like
            raise KubeError(f"{what}: {type(exc).__name__}") from None

    def get_deployment(self, namespace: str, name: str) -> DeploymentStatus:
        dep = self._call(
            f"GET deployment {namespace}/{name}",
            self._apps().read_namespaced_deployment,
            name,
            namespace,
        )
        spec = dep.spec.replicas if dep.spec and dep.spec.replicas is not None else 1
        st = dep.status
        labels = (dep.spec.selector.match_labels or {}) if dep.spec and dep.spec.selector else {}
        return DeploymentStatus(
            spec_replicas=spec,
            replicas=(st.replicas or 0) if st else 0,
            ready_replicas=(st.ready_replicas or 0) if st else 0,
            terminating_replicas=(getattr(st, "terminating_replicas", None) or 0) if st else 0,
            selector=tuple(sorted(labels.items())),
        )

    def get_scale(self, namespace: str, name: str) -> int:
        scale = self._call(
            f"GET scale {namespace}/{name}",
            self._apps().read_namespaced_deployment_scale,
            name,
            namespace,
        )
        return (scale.spec.replicas or 0) if scale.spec else 0

    def set_scale(self, namespace: str, name: str, replicas: int) -> None:
        if replicas not in (0, 1):
            raise KubeError(f"refusing to scale {namespace}/{name} to {replicas}")
        self._call(
            f"PATCH scale {namespace}/{name}",
            self._apps().patch_namespaced_deployment_scale,
            name,
            namespace,
            {"spec": {"replicas": replicas}},
            _content_type="application/merge-patch+json",
        )

    def list_pods(self, namespace: str, selector: dict[str, str]) -> list[PodInfo]:
        if not selector:
            raise KubeError(f"LIST pods {namespace}: the Deployment has no label selector")
        pods = self._call(
            f"LIST pods {namespace}",
            self._core_api().list_namespaced_pod,
            namespace,
            label_selector=selector_string(selector),
            limit=10,
        )
        return [_pod_info(p) for p in pods.items or []]

    def read_log(self, namespace: str, pod: str, container: str) -> str:
        return self._call(
            f"GET log {namespace}/{pod}",
            self._core_api().read_namespaced_pod_log,
            pod,
            namespace,
            container=container or None,
            tail_lines=LOG_TAIL_LINES,
            limit_bytes=LOG_LIMIT_BYTES,
        )


class DisabledKubeClient:
    """GAMES_K8S_MODE=disabled: local development without a cluster."""

    def get_deployment(self, namespace: str, name: str) -> DeploymentStatus:
        raise KubeError("Kubernetes access is disabled (GAMES_K8S_MODE=disabled)")

    def get_scale(self, namespace: str, name: str) -> int:
        raise KubeError("Kubernetes access is disabled (GAMES_K8S_MODE=disabled)")

    def set_scale(self, namespace: str, name: str, replicas: int) -> None:
        raise KubeError("Kubernetes access is disabled (GAMES_K8S_MODE=disabled)")

    def list_pods(self, namespace: str, selector: dict[str, str]) -> list[PodInfo]:
        raise KubeError("Kubernetes access is disabled (GAMES_K8S_MODE=disabled)")

    def read_log(self, namespace: str, pod: str, container: str) -> str:
        raise KubeError("Kubernetes access is disabled (GAMES_K8S_MODE=disabled)")


_client: KubeClient | None = None


def get_kube() -> KubeClient:
    global _client
    if _client is None:
        if settings.K8S_MODE == "disabled":
            _client = DisabledKubeClient()
        else:
            _client = RealKubeClient(settings.K8S_MODE, settings.K8S_TIMEOUT_SECONDS)
    return _client


def set_kube(client: KubeClient | None) -> None:
    """Swap the client (tests use a fake)."""
    global _client
    _client = client


def phase(status: DeploymentStatus | None) -> str:
    """What the UI shows: off, starting, running, stopping, or unknown (no reading)."""
    if status is None:
        return "unknown"
    if status.spec_replicas <= 0:
        return "stopping" if (status.replicas or status.terminating_replicas) else "off"
    return "running" if status.ready_replicas >= 1 else "starting"
