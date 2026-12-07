"""Kubernetes workloads from rendered manifests: plain YAML, `helm template` output or `kustomize build` output.

gaugeloom never runs Helm or kubectl and never connects to a cluster. It reads the YAML the user already has
(or renders themselves) and adds the workloads to the inventory, so the cluster's in-cluster services get
alarms next to the AWS resources around them.

Container Insights names a workload's pods by the owning workload: its PodName dimension is the Deployment,
StatefulSet or DaemonSet name, which is why the manifest name is enough to build the alarm dimensions.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

WORKLOADS = {"Deployment", "StatefulSet", "DaemonSet"}
SKIP_DIRS = {".git", "node_modules", "charts", ".terraform", "vendor"}


def _docs(path: Path) -> list[tuple[Path, dict]]:
    files = (
        [path] if path.is_file() else [p for p in sorted(path.rglob("*")) if p.suffix in (".yaml", ".yml") and not SKIP_DIRS & set(p.parts)]
    )
    out = []
    for f in files:
        try:
            docs = list(yaml.safe_load_all(f.read_text(encoding="utf-8")))
        except (yaml.YAMLError, OSError, UnicodeDecodeError):
            continue  # a Helm template with {{ }} is not YAML until rendered; skipped
        for d in docs:
            if isinstance(d, dict) and d.get("kind") == "List":
                out += [(f, i) for i in d.get("items") or [] if isinstance(i, dict)]
            elif isinstance(d, dict) and d.get("apiVersion") and d.get("kind"):
                out.append((f, d))
    return out


def _limits(spec: dict) -> tuple[bool, bool]:
    containers = ((spec.get("template") or {}).get("spec") or {}).get("containers") or []
    cpu = bool(containers) and all(((c.get("resources") or {}).get("limits") or {}).get("cpu") for c in containers)
    mem = bool(containers) and all(((c.get("resources") or {}).get("limits") or {}).get("memory") for c in containers)
    return cpu, mem


def read(paths: list[str | Path]) -> dict:
    """Return {resources, relations, skipped, files} for the manifests under the given paths."""
    docs: list[tuple[Path, dict]] = []
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            raise ValueError(f"{p}: no such file or directory")
        docs += _docs(p)
    resources: dict[str, dict] = {}
    relations: list[dict] = []
    skipped: list[str] = []
    hpas, scaled, crons = [], [], []
    for f, d in docs:
        kind = d["kind"]
        meta = d.get("metadata") or {}
        name = meta.get("name")
        ns = meta.get("namespace") or "default"
        if not name:
            continue
        if kind in WORKLOADS:
            spec = d.get("spec") or {}
            cpu, mem = _limits(spec)
            rid = f"k8s:{ns}/{kind.lower()}/{name}"
            resources[rid] = {
                "kind": "k8s_workload",
                "id": rid,
                "name": name,
                "label": name if ns == "default" else f"{ns}/{name}",
                "source_type": f"Kubernetes {kind}",
                "props": {
                    "namespace": ns,
                    "workload_kind": kind,
                    "replicas": spec.get("replicas") if kind != "DaemonSet" else None,
                    "cpu_limit": cpu,
                    "memory_limit": mem,
                    "hpa_min": None,
                    "hpa_max": None,
                    "file": str(f),
                },
                "tags": dict(meta.get("labels") or {}),
                "flags": [],
            }
        elif kind == "HorizontalPodAutoscaler":
            hpas.append((ns, d))
        elif kind == "ScaledObject":
            scaled.append((ns, d))
        elif kind in ("CronJob", "Job"):
            crons.append((ns, kind, name, f))
        # Config, RBAC and networking objects (ConfigMap, Secret, Service, Ingress...) run nothing: no metrics, no warning.
    by_name = {(r["props"]["namespace"], r["props"]["workload_kind"], r["name"]): r for r in resources.values()}
    for ns, d in hpas:
        ref = (d.get("spec") or {}).get("scaleTargetRef") or {}
        target = by_name.get((ns, ref.get("kind"), ref.get("name")))
        if target:
            spec = d.get("spec") or {}
            target["props"]["hpa_min"] = spec.get("minReplicas", 1)
            target["props"]["hpa_max"] = spec.get("maxReplicas")
    for ns, d in scaled:
        spec = d.get("spec") or {}
        ref = spec.get("scaleTargetRef") or {}
        target = by_name.get((ns, ref.get("kind") or "Deployment", ref.get("name")))
        if not target:
            continue
        target["props"]["hpa_min"] = spec.get("minReplicaCount", 0)
        target["props"]["hpa_max"] = spec.get("maxReplicaCount", 100)
        for trig in spec.get("triggers") or []:
            if trig.get("type") == "aws-sqs-queue":
                url = str((trig.get("metadata") or {}).get("queueURL") or "")
                queue = url.rstrip("/").rsplit("/", 1)[-1] if url else None
                if queue:
                    relations.append({"from": f"sqs-name:{queue}", "rel": "triggers", "to": target["id"], "mode": "poll"})
    for ns, kind, name, _ in crons:
        skipped.append(f"{kind} {ns}/{name} (Container Insights has no job metrics; watch it from the job's own output)")
    return {"resources": list(resources.values()), "relations": relations, "skipped": skipped, "files": len({str(f) for f, _ in docs})}


def merge(inv: dict, paths: list[str | Path]) -> dict:
    """Add manifest workloads to an inventory. Links KEDA SQS triggers to queues the IaC defines, by queue name."""
    got = read(paths)
    queues = {r["name"]: r["id"] for r in inv["resources"] if r["kind"] == "sqs_queue" and r.get("name")}
    clusters = [r for r in inv["resources"] if r["kind"] == "eks_cluster"]
    for r in got["resources"]:
        if len(clusters) == 1:
            r["props"]["cluster"] = clusters[0]["name"]
            r["props"]["container_insights"] = clusters[0]["props"].get("container_insights")
        else:
            r["props"]["cluster"] = None
            r["props"]["container_insights"] = None
        inv["resources"].append(r)
    for rel in got["relations"]:
        q = queues.get(re.sub(r"^sqs-name:", "", rel["from"]))
        if q:
            inv["relations"].append({**rel, "from": q})
    if got["resources"] and len(clusters) != 1:
        inv.setdefault("warnings", []).append(
            f"Kubernetes workloads: the IaC has {len(clusters)} EKS clusters, so the cluster name is a parameter and "
            "Container Insights is assumed on (with enhanced observability, the add-on's default); confirm both"
        )
    if "read" in inv:
        inv["read"]["total"] = inv["read"].get("total", 0) + len(got["resources"])
    for s in got["skipped"]:
        inv.setdefault("warnings", []).append(f"Kubernetes {s}: not monitored")
    src = inv.setdefault("source", {})
    src["kubernetes"] = {"paths": [str(p) for p in paths], "files": got["files"], "workloads": len(got["resources"])}
    inv["resources"].sort(key=lambda r: (r["kind"], r["label"], r["id"]))
    return inv
