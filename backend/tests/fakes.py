"""A fake Kubernetes client: Deployments in memory, every call recorded."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.kube import DeploymentStatus, KubeError, PodInfo


@dataclass
class FakeDeployment:
    spec_replicas: int = 1
    replicas: int = 1
    ready_replicas: int = 1
    terminating_replicas: int = 0


@dataclass
class FakeKube:
    deployments: dict[tuple[str, str], FakeDeployment] = field(default_factory=dict)
    calls: list[tuple[str, str, str]] = field(default_factory=list)
    fail_reads: set[tuple[str, str]] = field(default_factory=set)
    fail_writes: set[tuple[str, str]] = field(default_factory=set)
    # namespace -> pods, and (namespace, pod) -> raw log text, for the log panel.
    pods: dict[str, list[PodInfo]] = field(default_factory=dict)
    logs: dict[tuple[str, str], str] = field(default_factory=dict)
    fail_logs: set[str] = field(default_factory=set)

    def add(self, namespace: str, name: str, replicas: int = 1, ready: int | None = None):
        dep = FakeDeployment(replicas, replicas, replicas if ready is None else ready)
        self.deployments[(namespace, name)] = dep
        return dep

    def _get(self, namespace: str, name: str) -> FakeDeployment:
        if (namespace, name) in self.fail_reads:
            raise KubeError(f"GET {namespace}/{name}: HTTP 403 Forbidden")
        try:
            return self.deployments[(namespace, name)]
        except KeyError:
            raise KubeError(f"GET {namespace}/{name}: HTTP 404 Not Found") from None

    def get_deployment(self, namespace: str, name: str) -> DeploymentStatus:
        self.calls.append(("get_deployment", namespace, name))
        d = self._get(namespace, name)
        return DeploymentStatus(
            d.spec_replicas,
            d.replicas,
            d.ready_replicas,
            d.terminating_replicas,
            selector=(("app.kubernetes.io/name", name),),
        )

    def get_scale(self, namespace: str, name: str) -> int:
        self.calls.append(("get_scale", namespace, name))
        return self._get(namespace, name).spec_replicas

    def set_scale(self, namespace: str, name: str, replicas: int) -> None:
        self.calls.append(("set_scale", namespace, name))
        if (namespace, name) in self.fail_writes:
            raise KubeError(f"PATCH scale {namespace}/{name}: HTTP 403 Forbidden")
        d = self._get(namespace, name)
        d.spec_replicas = replicas
        # The pod doesn't come or go at once: status catches up later (see settle()).

    def list_pods(self, namespace: str, selector: dict[str, str]) -> list[PodInfo]:
        self.calls.append(
            ("list_pods", namespace, ",".join(f"{k}={v}" for k, v in selector.items()))
        )
        if namespace in self.fail_logs:
            raise KubeError(f"LIST pods {namespace}: HTTP 403 Forbidden")
        return list(self.pods.get(namespace, []))

    def read_log(self, namespace: str, pod: str, container: str) -> str:
        self.calls.append(("read_log", namespace, pod))
        return self.logs.get((namespace, pod), "")

    def settle(self, namespace: str, name: str) -> None:
        d = self.deployments[(namespace, name)]
        d.replicas = d.spec_replicas
        d.ready_replicas = d.spec_replicas
        d.terminating_replicas = 0

    def writes(self) -> list[tuple[str, str, str]]:
        return [c for c in self.calls if c[0] == "set_scale"]
