"""Facts derived from the inventory. Questions, defaults and the designer read only these."""

from __future__ import annotations

from typing import Any

from . import observability as obs

ENTRY_KINDS = ("apigw_rest_api", "apigw_v2_api", "load_balancer")
COMPUTE_KINDS = ("lambda_function", "ecs_service", "ec2_instance", "autoscaling_group", "eks_cluster")
DB_KINDS = ("rds_instance", "rds_cluster", "dynamodb_table")


def of_kind(inv: dict, *kinds: str) -> list[dict]:
    return [r for r in inv["resources"] if r["kind"] in kinds]


def entrypoints(inv: dict) -> list[dict]:
    """User-facing entry points with their routes, for journeys and SLO alerts."""
    out = []
    for r in of_kind(inv, *ENTRY_KINDS):
        if r["kind"] == "load_balancer" and r["props"].get("scheme") == "internal":
            continue
        routes = [rt for rt in inv["routes"] if rt["api"] == r["id"]]
        out.append(
            {
                "id": r["id"],
                "label": r["label"],
                "kind": r["kind"],
                "routes": [f"{rt['method']} {rt['path']}" for rt in routes],
            }
        )
    return out


def compute(inv: dict, app_hints: dict | None = None) -> dict[str, Any]:
    queues = [q for q in of_kind(inv, "sqs_queue") if not q["props"].get("is_dlq")]
    dbs = of_kind(inv, *DB_KINDS)
    relational = of_kind(inv, "rds_instance", "rds_cluster")
    lambdas = of_kind(inv, "lambda_function")
    eps = entrypoints(inv)
    facts: dict[str, Any] = {
        "has_db": bool(dbs),
        "has_relational_db": bool(relational),
        "multi_az": bool(relational) and all(r["props"].get("multi_az") for r in relational),
        "has_queue": bool(queues),
        "queue_has_dlq": any(q["props"].get("has_dlq") for q in queues),
        "queue_missing_dlq": any(not q["props"].get("has_dlq") for q in queues),
        "has_async_lambda": any(fn["props"].get("invoked_async") and not fn["props"].get("scheduled") for fn in lambdas),
        "has_scheduled_jobs": any(fn["props"].get("scheduled") for fn in lambdas)
        or any(r["props"].get("schedule") for r in of_kind(inv, "event_rule", "schedule")),
        "has_autoscaling": bool(of_kind(inv, "autoscaling_group", "scalable_target")),
        "has_public_entrypoint": bool(eps),
        "has_compute": bool(of_kind(inv, *COMPUTE_KINDS)),
        "has_eks": bool(of_kind(inv, "eks_cluster")),
        "has_amp": bool(of_kind(inv, "prometheus_workspace")),
        "has_amg": bool(of_kind(inv, "grafana_workspace")),
        "regions_count": max(1, len(inv.get("regions") or [])),
        "envs_detected": len(inv.get("environments") or []),
        "envs": list(inv.get("environments") or []),
        "entrypoints": eps,
        "existing_alarm_count": len(inv.get("existing_alarms") or []),
        "has_existing_observability": obs.has_existing(inv),
        "existing_tools": obs.tools(inv),
        "iac_format": (inv.get("source") or {}).get("format"),
        "unresolved_count": len(inv.get("unresolved") or []),
        "resource_count": len(inv["resources"]),
        "app_hints": bool(app_hints and (app_hints.get("routes") or app_hints.get("services"))),
        "hint_routes": (app_hints or {}).get("routes", []),
        "hint_services": (app_hints or {}).get("services", []),
    }
    # Names per question subject, so a question names "orders-queue", not "your queue".
    facts["subjects"] = {
        "db": [r["label"] for r in dbs],
        "queue": [q["label"] for q in queues if q["props"].get("has_dlq")] or [q["label"] for q in queues],
        "queue_all": [q["label"] for q in queues],
        "dlq_parent": [q["label"] for q in queues if q["props"].get("has_dlq")],
        "async_lambda": [fn["label"] for fn in lambdas if fn["props"].get("invoked_async") and not fn["props"].get("scheduled")],
        "scheduled": [fn["label"] for fn in lambdas if fn["props"].get("scheduled")],
        "autoscaling": [r["label"].removesuffix("-scaling") for r in of_kind(inv, "autoscaling_group", "scalable_target")],
        "entrypoint": [e["label"] for e in eps],
        "existing_obs": obs.summary(inv),
    }
    return facts
