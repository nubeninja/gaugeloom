"""Facts derived from the inventory. Questions, defaults and the designer read only these."""

from __future__ import annotations

from typing import Any

from . import observability as obs

ENTRY_KINDS = ("apigw_rest_api", "apigw_v2_api", "load_balancer")
COMPUTE_KINDS = ("lambda_function", "ecs_service", "ec2_instance", "autoscaling_group", "eks_cluster", "k8s_workload")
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


GRAFANA_STACK = {"Grafana", "Grafana Agent", "Prometheus"}
VENDORS = {"Datadog", "New Relic", "Dynatrace", "Sumo Logic", "Splunk Observability", "Elastic", "Elastic APM", "Honeycomb"}


def recommend_platform(facts: dict[str, Any]) -> dict[str, Any]:
    """Suggest where the dashboards should live, from what discovery found. A suggestion, never a decision:
    the user picks, and the reason is shown with it. Rules run in order and the first match wins."""
    tools = facts["existing_tools"]
    grafana = [t for t in tools if t in GRAFANA_STACK]
    vendors = [t for t in tools if t in VENDORS]
    n = facts["resource_count"]
    cw_dashboards = facts.get("existing_dashboards") or []
    if grafana:
        value, reason = "grafana_self_hosted", f"the IaC already runs {', '.join(grafana)}, so a Grafana you operate fits what you have."
        label = "Grafana self-hosted"
    elif cw_dashboards:
        # Building on what exists beats moving it: the new graphs and alarms go next to the dashboard the team uses.
        value, label = "cloudwatch", "CloudWatch"
        names = ", ".join(cw_dashboards[:2]) + (f" and {len(cw_dashboards) - 2} more" if len(cw_dashboards) > 2 else "")
        reason = f"the IaC already has the CloudWatch dashboard {names}; the design adds to it instead of moving your team to a new tool."
        if facts["has_amp"] or facts["has_eks"]:
            reason += " Grafana Cloud is the alternative if you want Kubernetes and Prometheus metrics in one place."
    elif facts["has_amp"] or facts["has_eks"]:
        value = "grafana_cloud"
        label = "Grafana Cloud"
        reason = "Kubernetes and Prometheus metrics do not all live in CloudWatch; one hosted Grafana reads both and you run nothing."
    else:
        value = "cloudwatch"
        label = "CloudWatch"
        reason = f"the {n} resources found are AWS-managed services that CloudWatch already has metrics for; there is nothing to host or sign up for."
    notes = []
    if facts["regions_count"] > 1:
        notes.append(
            f"The stack spans {facts['regions_count']} regions: CloudWatch can chart several regions on one dashboard, and Grafana makes that easier."
        )
    if vendors:
        notes.append(f"Found {', '.join(vendors)}: gaugeloom cannot write there, so the report lists what it covers and what to retire.")
    return {"value": value, "label": label, "reason": reason, "suggestion": f"{label}, because {reason}", "notes": notes}


def compute(inv: dict, app_hints: dict | None = None, evidence: list[dict] | None = None) -> dict[str, Any]:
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
        "has_stream_consumer": any(fn["props"].get("polls_stream") for fn in lambdas),
        "queue_has_dlq": any(q["props"].get("has_dlq") for q in queues),
        "queue_missing_dlq": any(not q["props"].get("has_dlq") for q in queues),
        "has_async_lambda": any(fn["props"].get("invoked_async") and not fn["props"].get("scheduled") for fn in lambdas),
        "has_scheduled_jobs": any(fn["props"].get("scheduled") for fn in lambdas)
        or any(r["props"].get("schedule") for r in of_kind(inv, "event_rule", "schedule")),
        "has_autoscaling": bool(of_kind(inv, "autoscaling_group", "scalable_target")),
        "has_public_entrypoint": bool(eps),
        "has_compute": bool(of_kind(inv, *COMPUTE_KINDS)),
        "has_eks": bool(of_kind(inv, "eks_cluster", "k8s_workload")),
        "has_k8s_workloads": bool(of_kind(inv, "k8s_workload")),
        "has_amp": bool(of_kind(inv, "prometheus_workspace")),
        "has_amg": bool(of_kind(inv, "grafana_workspace")),
        "regions_count": max(1, len(inv.get("regions") or [])),
        "envs_detected": len(inv.get("environments") or []),
        "envs": list(inv.get("environments") or []),
        "entrypoints": eps,
        "existing_alarm_count": len(inv.get("existing_alarms") or []),
        "existing_dashboards": [d.get("name") or d.get("id") for d in (inv.get("observability") or {}).get("dashboards") or []],
        "has_existing_observability": obs.has_existing(inv),
        "existing_tools": obs.tools(inv),
        "iac_format": (inv.get("source") or {}).get("format"),
        "unresolved_count": len(inv.get("unresolved") or []),
        "resource_count": len(inv["resources"]),
        "app_hints": bool(app_hints and (app_hints.get("routes") or app_hints.get("services"))),
        "hint_routes": (app_hints or {}).get("routes", []),
        "hint_services": (app_hints or {}).get("services", []),
    }
    facts["discovered"] = bool(inv["resources"])
    facts["evidence"] = list(evidence or [])
    facts["platform"] = recommend_platform(facts)
    # Names per question subject, so a question names "orders-queue", not "your queue".
    facts["subjects"] = {
        "db": [r["label"] for r in dbs],
        "queue": [q["label"] for q in queues if q["props"].get("has_dlq")] or [q["label"] for q in queues],
        "queue_all": [q["label"] for q in queues] + [fn["label"] for fn in lambdas if fn["props"].get("polls_stream")],
        "dlq_parent": [q["label"] for q in queues if q["props"].get("has_dlq")],
        "async_lambda": [fn["label"] for fn in lambdas if fn["props"].get("invoked_async") and not fn["props"].get("scheduled")],
        "scheduled": [fn["label"] for fn in lambdas if fn["props"].get("scheduled")],
        "autoscaling": [r["label"].removesuffix("-scaling") for r in of_kind(inv, "autoscaling_group", "scalable_target")],
        "entrypoint": [e["label"] for e in eps],
        "existing_obs": obs.summary(inv),
        "capacity": [
            r["label"]
            for r in of_kind(inv, *COMPUTE_KINDS, "rds_instance", "rds_cluster", "sqs_queue")
            if (r["kind"] != "lambda_function" or r["props"].get("reserved_concurrency") or r["props"].get("timeout_s"))
            and (r["kind"] != "k8s_workload" or r["props"].get("cpu_limit") or r["props"].get("memory_limit"))
        ],
    }
    return facts
