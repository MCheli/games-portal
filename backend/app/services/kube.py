"""The only Kubernetes calls the portal makes, on one named Deployment per game:

- GET  apps/v1 deployments/<name>        (live status for the UI and /api/status)
- GET  apps/v1 deployments/<name>/scale  (the reconciler's current replica count)
- PATCH apps/v1 deployments/<name>/scale (set replicas to 0 or 1)

Nothing is listed, nothing else is read or written. The calls are synchronous (the official
client); callers run them in a thread (asyncio.to_thread).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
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


class KubeClient(Protocol):
    def get_deployment(self, namespace: str, name: str) -> DeploymentStatus: ...

    def get_scale(self, namespace: str, name: str) -> int: ...

    def set_scale(self, namespace: str, name: str, replicas: int) -> None: ...


class RealKubeClient:
    """kubernetes.client against the in-cluster service account (or a kubeconfig in dev)."""

    def __init__(self, mode: str, timeout: float):
        self._mode = mode
        self._timeout = timeout
        self._api = None
        self._lock = threading.Lock()

    def _apps(self):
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
            return self._api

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
        return DeploymentStatus(
            spec_replicas=spec,
            replicas=(st.replicas or 0) if st else 0,
            ready_replicas=(st.ready_replicas or 0) if st else 0,
            terminating_replicas=(getattr(st, "terminating_replicas", None) or 0) if st else 0,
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


class DisabledKubeClient:
    """GAMES_K8S_MODE=disabled: local development without a cluster."""

    def get_deployment(self, namespace: str, name: str) -> DeploymentStatus:
        raise KubeError("Kubernetes access is disabled (GAMES_K8S_MODE=disabled)")

    def get_scale(self, namespace: str, name: str) -> int:
        raise KubeError("Kubernetes access is disabled (GAMES_K8S_MODE=disabled)")

    def set_scale(self, namespace: str, name: str, replicas: int) -> None:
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
