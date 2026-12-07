"""Deterministic question selection over inventory facts and the question bank.

The same inventory, hints, evidence and answers always give the same questions. Claude only phrases
and explains them; it never adds, drops or reorders questions on its own. There is no cap: every
applicable question is asked, because a question left unasked leaves its alarms waiting.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from . import predicate

DATA = Path(__file__).resolve().parents[2] / "data"
LAYER_ORDER = {"core": 0, "resource": 1, "governance": 2, "application": 3, "follow_up": 4}
OPTIONAL = {"last_incident"}
# Questions whose answers become thresholds: they never have a default.
NUMERIC = {
    "journeys",
    "rto_rpo",
    "queue_staleness",
    "async_failures",
    "scheduled_jobs",
    "capacity_limits",
    "traffic_shape",
    "sla",
    "error_baseline",
    "sla_details",
}


def load_bank(path: Path | None = None) -> list[dict]:
    bank = yaml.safe_load((path or DATA / "question-bank.yaml").read_text(encoding="utf-8"))["questions"]
    ids = [q["id"] for q in bank]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate question ids in bank")
    for q in bank:
        for key in ("id", "layer", "ask", "changes", "why"):
            if not q.get(key):
                raise ValueError(f"question {q.get('id')}: missing {key}")
        if q.get("default") is not None and q["id"] in NUMERIC:
            raise ValueError(f"question {q['id']}: sets thresholds, so it may not have a default")
        if q.get("options"):
            opts = q["options"]
            if not 2 <= len(opts) <= 4:
                raise ValueError(f"question {q['id']}: a picker needs 2 to 4 options, has {len(opts)}")
            if not q.get("header") or len(q["header"]) > 12:
                raise ValueError(f"question {q['id']}: options need a header of at most 12 characters")
            for o in opts:
                if not all(o.get(k) is not None for k in ("value", "label", "description")):
                    raise ValueError(f"question {q['id']}: every option needs value, label and description")
            if q.get("default") is not None and q["default"] not in [o["value"] for o in opts]:
                raise ValueError(f"question {q['id']}: default is not one of the options")
        for fu in q.get("follow_ups") or []:
            if fu["ask_id"] not in ids:
                raise ValueError(f"question {q['id']}: follow-up {fu['ask_id']} not in bank")
    return bank


def computed_default(name: str, facts: dict) -> Any:
    if name == "journeys":
        hint_summaries = {f"{r['method']} {r['path']}": r.get("summary") for r in facts.get("hint_routes", [])}
        out = []
        for ep in facts["entrypoints"][:3]:
            routes = ep["routes"][:3]
            label = ", ".join(f"{r} ({hint_summaries[r]})" if hint_summaries.get(r) else r for r in routes) or "all traffic"
            out.append(
                {
                    "name": f"{ep['label']}: {label}",
                    "entrypoint": ep["label"],
                    "routes": routes,
                    "availability_pct": None,
                    "latency_ms": None,
                    "latency_pct": None,
                }
            )
        return out
    if name == "tooling":
        outputs = ["cloudwatch", "grafana"]
        if facts.get("has_amp"):
            outputs.insert(1, "prometheus")
        return {
            "outputs": outputs,
            "grafana_datasource": "prometheus" if facts.get("has_amp") else "cloudwatch",
            "notify": [{"type": "email", "target": None}],
        }
    if name == "dashboard_home":
        return facts["platform"]["value"]
    if name == "environments":
        envs = facts.get("envs", [])
        prod = [e for e in envs if "prod" in e.lower() and "preprod" not in e.lower()]
        return {"alert": prod or envs[:1]}
    if name == "dependencies":
        return list(facts.get("hint_services", []))
    raise ValueError(f"unknown default_from: {name}")


def _render(q: dict, facts: dict) -> dict:
    subjects = facts["subjects"].get(q.get("subject", ""), []) if q.get("subject") else []
    if q.get("subject") == "envs":
        subjects = facts.get("envs", [])
    names = ", ".join(subjects[:4]) + (f" and {len(subjects) - 4} more" if len(subjects) > 4 else "")
    default = computed_default(q["default_from"], facts) if q.get("default_from") else q.get("default")
    rec = facts.get("platform") if q.get("default_from") == "dashboard_home" else None
    ask = q["ask"].replace("{resource}", names or "this stack")
    if rec:
        ask = ask.replace("{recommendation}", rec["suggestion"][0].upper() + rec["suggestion"][1:].rstrip(".") + ".")
    item = {
        "id": q["id"],
        "layer": q["layer"],
        "ask": ask,
        "subjects": subjects,
        "default": default,
        "answer": q.get("answer", "text"),
        "why": q["why"],
        "changes": q["changes"],
    }
    found = [e for e in (facts.get("evidence") or []) if e.get("kind") in (q.get("evidence") or [])]
    if found:
        item["evidence"] = [{k: e.get(k) for k in ("cite", "quote", "kind", "value", "unit", "confidence")} for e in found[:6]]
        item["confirm"] = True
    if q.get("options"):
        item["header"] = q["header"]
        item["options"] = _options(q["options"], default, rec)
    if rec and rec["notes"]:
        item["notes"] = rec["notes"]
    return item


def _options(options: list[dict], default: Any, rec: dict | None) -> list[dict]:
    """Picker choices, the default first. A suggestion from discovery is marked Recommended and carries its
    reason; any other default is only marked default, since it is an assumption."""
    out = []
    for o in options:
        item = {"value": o["value"], "label": o["label"], "description": o["description"]}
        if default is not None and o["value"] == default:
            item["recommended"] = True
            item["label"] += " (Recommended)" if rec else " (default)"
            if rec:
                item["description"] = rec["reason"][0].upper() + rec["reason"][1:]
        out.append(item)
    return sorted(out, key=lambda i: not i.get("recommended"))


def select(facts: dict, bank: list[dict] | None = None, answered: dict | None = None) -> dict:
    """Round 1: every applicable question, ranked by layer. No cap.

    ``answered`` skips questions already settled (asked before the IaC was read)."""
    bank = bank or load_bank()
    answered = answered or {}
    applicable = []
    for idx, q in enumerate(bank):
        if q["layer"] == "follow_up":
            continue
        if predicate.evaluate(q.get("applies_when"), facts):
            applicable.append((LAYER_ORDER[q["layer"]], q["id"] in OPTIONAL, idx, q))
    applicable.sort(key=lambda t: t[:3])
    asked = [_render(q, facts) for _, _, _, q in applicable if q["id"] not in answered]
    return {
        "round": 1,
        "questions": asked,
        "not_applicable": sorted(q["id"] for q in bank if q["layer"] != "follow_up" and q["id"] not in {t[3]["id"] for t in applicable}),
        "inferred_from_iac": inferred(facts),
    }


def follow_ups(answers: dict, bank: list[dict] | None = None, facts: dict | None = None) -> list[dict]:
    """Follow-ups unlocked by answers, never re-asking an answered id. Call again after each round: a follow-up's
    answer can unlock further follow-ups, and an answered id is never asked twice, so it always ends."""
    bank = bank or load_bank()
    by_id = {q["id"]: q for q in bank}
    out = []
    for q in bank:
        if q["id"] not in answers:
            continue
        ans = answers[q["id"]]
        names = dict(ans) if isinstance(ans, dict) else {}
        names["value"] = ans
        for fu in q.get("follow_ups") or []:
            try:
                hit = predicate.evaluate(fu["when"], names)
            except predicate.PredicateError:
                hit = False
            if hit and fu["ask_id"] not in answers and fu["ask_id"] not in [o["id"] for o in out]:
                out.append(_render(by_id[fu["ask_id"]], facts or {"subjects": {}}))
    return out


def inferred(facts: dict) -> list[str]:
    """What the inventory already answered, so it is never asked. Shown in the report."""
    notes = []
    if facts["has_relational_db"]:
        notes.append("database Multi-AZ: " + ("yes" if facts["multi_az"] else "no (single-AZ; failover alerts not applicable)"))
    if facts["has_queue"]:
        notes.append("dead-letter queues: " + ("configured" if facts["queue_has_dlq"] else "none"))
        if facts["queue_missing_dlq"]:
            notes.append("at least one queue has no dead-letter queue (flagged as a design risk)")
    notes.append(f"regions: {facts['regions_count']}")
    notes.append("environments: " + (", ".join(facts["envs"]) if facts["envs"] else "not tagged (one environment assumed)"))
    if facts["entrypoints"]:
        notes.append("entry points: " + ", ".join(e["label"] for e in facts["entrypoints"]))
    if facts["existing_alarm_count"]:
        notes.append(f"existing alarms in IaC: {facts['existing_alarm_count']} (kept; duplicates are not generated)")
    found = facts.get("subjects", {}).get("existing_obs") or []
    if found:
        notes.append("existing observability in IaC: " + "; ".join(found))
    elif "has_existing_observability" in facts:
        notes.append("existing observability in IaC: none found (alarms, dashboards, agents, tracing)")
    if facts["has_autoscaling"]:
        notes.append("autoscaling: configured")
    return notes


def answers_template(selection: dict) -> dict:
    """A ready-to-edit answers file: every asked question, with its default where it has one (routing and
    layout choices) and null where it has none (numbers: an unanswered one leaves its alarms waiting)."""
    return {q["id"]: q["default"] for q in selection["questions"]}
