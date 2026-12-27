"""Turn inventory + metric map + answers into a design: alerts, dashboard rows, Tier 2 suggestions.

Everything here is deterministic. Generators only render the design; checks only read it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from . import conventions, improve, predicate, questions
from . import facts as factmod
from .inventory import is_unresolved

DATA = Path(__file__).resolve().parents[2] / "data"
DEFAULT_ALERT_BUDGET = 15
TIER2_BUDGET = {"small": 3, "medium": 8, "large": 99}

# Multiwindow, multi-burn-rate SLO alerts (Google SRE workbook, "Alerting on SLOs").
BURN_RATES = [
    {"severity": "page", "long_s": 3600, "short_s": 300, "factor": 14.4, "budget_spent": "2% of a 30-day budget in 1 hour"},
    {"severity": "ticket", "long_s": 21600, "short_s": 1800, "factor": 6.0, "budget_spent": "5% of a 30-day budget in 6 hours"},
]


def load_map(path: Path | None = None) -> dict:
    return yaml.safe_load((path or DATA / "metric-map.yaml").read_text(encoding="utf-8"))


def tier2_candidates(inv: dict, mmap: dict) -> list[dict]:
    out = []
    for res in inv["resources"]:
        spec = mmap["kinds"].get(res["kind"])
        if not spec:
            continue
        for t2 in spec.get("tier2") or []:
            if predicate.evaluate(t2.get("applies_when"), _res_names(res)):
                out.append({**t2, "resource": res["label"], "kind": res["kind"]})
    return out


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _res_names(res: dict) -> dict:
    names = dict(res["props"])
    names["name"] = res["name"]
    names["kind"] = res["kind"]
    return names


_INDEX = re.compile(r"\[[^\]]*\]")


def _alarm_resources(alarm: dict, resources: list[dict]) -> list[dict]:
    """The resources an existing alarm reads. Terraform references mostly drop count and for_each keys, so where
    several instances share an address, the key named in the reference, or else the alarm's own key, picks one."""
    targets = alarm.get("targets") or []
    own = _INDEX.findall(alarm["id"])
    hits = []
    for target in targets:
        if any(t.startswith(target + "[") for t in targets):
            continue  # Terraform lists both main[0] and main; the exact one counts
        key = _INDEX.findall(target)
        same = [r for r in resources if _INDEX.sub("", r["id"]) == _INDEX.sub("", target)]
        if len(same) > 1:
            same = [r for r in same if _same_instance(_INDEX.findall(r["id"]), key, own)]
        hits += same
    return hits


def _same_instance(res: list[str], key: list[str], own: list[str]) -> bool:
    outer = len(res) - len(key)  # keys of the modules around the resource
    return res[outer:] == key and res[:outer] == own[:outer]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def _param_name(label: str, suffix: str) -> str:
    return "".join(p.capitalize() for p in re.split(r"[^A-Za-z0-9]+", label) if p) + suffix


def _get(answers: dict, path: str, default: Any = None) -> Any:
    cur: Any = answers
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return default
    return default if cur is None else cur


# Values IaC cannot know (they hold generated IDs) but whose shape is documented, so
# Prometheus selectors can still match them by name.
PROM_REGEX = {
    "LoadBalancer": "app/{name}/.*",
    "TargetGroup": "targetgroup/{name}/.*",
    "StateMachineArn": ".*:stateMachine:{name}",
}


SLO_WINDOW_DAYS = {"rolling_28d": 28, "rolling_30d": 30, "calendar_month": 30}


def schedule_period(expr: Any) -> int:
    """Seconds between runs for rate(); cron() is treated as at most daily."""
    m = re.match(r"rate\((\d+)\s+(minute|minutes|hour|hours|day|days)\)", str(expr or ""))
    if not m:
        return 86400
    n, unit = int(m.group(1)), m.group(2)
    secs = n * {"minute": 60, "minutes": 60, "hour": 3600, "hours": 3600, "day": 86400, "days": 86400}[unit]
    # Allow one interval of slack, in whole minutes, within CloudWatch's one-day period limit.
    return max(300, min(86400, ((secs * 2) // 60) * 60))


class Designer:
    def __init__(self, inv: dict, answers: dict, mmap: dict | None = None, alert_budget: int | None = None, overrides: dict | None = None):
        self.overrides = overrides or {}
        self.inv = inv
        self.answers = answers or {}
        self.mmap = mmap or load_map()
        self.facts = factmod.compute(inv)
        self.ids = {r["id"]: r for r in inv["resources"]}
        self.params: dict[str, dict] = {}
        self.alert_budget = alert_budget or DEFAULT_ALERT_BUDGET
        self.notes: list[str] = []
        self.assumptions: list[str] = list(self.answers.get("_assumed", []))
        self.existing_matches: list[dict] = []
        self.waiting: list[dict] = []

    # ---- policy from answers ----

    @property
    def criticality(self) -> str:
        return "high" if self.answers.get("downtime_cost", "internal") in ("revenue", "regulated") else "low"

    @property
    def oncall(self) -> str:
        return str(self.answers.get("oncall", "office_hours"))

    def alerting_envs(self) -> list[str] | None:
        envs = self.inv.get("environments") or []
        if len(envs) <= 1:
            return None
        return list(_get(self.answers, "environments.alert", []) or [e for e in envs if "prod" in e.lower()][:1])

    def route(self, severity: str, signal: str) -> str:
        """Final severity after on-call and criticality policy: page | ticket | digest."""
        if self.oncall == "nobody":
            digest = _get(self.answers, "digest_only.digest", ["saturation", "latency"])
            if severity == "page":
                severity = "ticket"
            if signal in digest:
                return "digest"
        return severity

    # ---- dimensions ----

    def dims(self, res: dict, spec: dict) -> dict[str, dict]:
        out = {}
        for dim, source in (spec.get("dimensions") or {}).items():
            out[dim] = self._dim_value(res, dim, source)
        return out

    def _owned(self, d: dict, res: dict) -> dict:
        """Mark which IaC resource a dimension value comes from, so an IaC patch can reference it."""
        return {**d, "owner": res["id"], "owner_kind": res["kind"]}

    def _dim_value(self, res: dict, dim: str, source: str) -> dict:
        if source == "name":
            if res["name"]:
                return self._owned({"value": res["name"]}, res)
            return self._owned(self._param(res, dim, f"{dim} of {res['label']} (generated name; read it from the deployed stack)"), res)
        if source == "stage":
            stages = res["props"].get("stages") or []
            if stages and "stage_assumed" not in res["flags"]:
                return {"value": stages[0]}
            return self._param(res, dim, f"Stage name of {res['label']}", default=stages[0] if stages else None)
        if source == "cluster":
            cl = next((self.ids[r["to"]] for r in self.inv["relations"] if r["rel"] == "runs_on" and r["from"] == res["id"]), None)
            if cl and cl["name"]:
                return self._owned({"value": cl["name"]}, cl)
            out = self._param(res, dim, f"ECS cluster name for {res['label']}")
            return self._owned(out, cl) if cl else out
        if source.startswith("static:"):
            return {"value": source.split(":", 1)[1]}
        if source == "lb_of_tg":
            lb = next(
                (
                    self.ids[r["from"]]
                    for r in self.inv["relations"]
                    if r["rel"] == "routes_to"
                    and r["to"] == res["id"]
                    and r["from"] in self.ids
                    and self.ids[r["from"]]["kind"] == "load_balancer"
                ),
                None,
            )
            if lb:
                spec = self.mmap["kinds"]["load_balancer"]["dimensions"]["LoadBalancer"]
                return self._dim_value(lb, "LoadBalancer", spec)
            return self._param(res, dim, f"LoadBalancer full name for target group {res['label']}")
        if source.startswith("param:"):
            hint = source.split(":", 1)[1]
            return self._owned(self._param(res, dim, f"{dim} of {res['label']}: {hint}"), res)
        if source.startswith("prop:"):
            _, key, hint = (source.split(":", 2) + [""])[:3]
            known = res["props"].get(key)
            if isinstance(known, str) and known and not known.startswith("<unresolved:"):
                return self._owned({"value": known}, res)
            return self._owned(self._param(res, dim, f"{dim} of {res['label']}: {hint or key}"), res)
        if source == "region":
            regions = self.inv.get("regions") or []
            if len(regions) == 1:
                return {"value": regions[0]}
            return self._param(res, dim, f"AWS region of {res['label']}", default=regions[0] if regions else None)
        raise ValueError(f"unknown dimension source {source}")

    def _param(self, res: dict, dim: str, description: str, default: Any = None) -> dict:
        name = _param_name(res["label"], dim)
        regex = PROM_REGEX[dim].format(name=re.escape(res["name"])) if dim in PROM_REGEX and res.get("name") else None
        self.params[name] = {
            "description": description,
            "default": default,
            "resource": res["label"],
            "dimension": dim,
            "prom_regex": regex,
        }
        return {"param": name, "value": default, "prom_regex": regex}

    # ---- thresholds ----

    def answer_for(self, qid: str, key: str | None, res: dict | None = None) -> Any:
        """An answer, per resource when the user gave one (a map of resource label to answer), else the shared one."""
        ans = self.answers.get(qid)
        if isinstance(ans, dict) and res is not None:
            per = ans.get(res["label"]) if res["label"] in ans else ans.get(res.get("name") or "")
            if per is not None:
                ans = per
        if key is None:
            return ans
        return ans.get(key) if isinstance(ans, dict) else None

    def cited(self, qid: str) -> str:
        """Where an answer came from when it was confirmed from a project document (answers._sources)."""
        src = (self.answers.get("_sources") or {}).get(qid)
        return f", from {src}" if src else ""

    def threshold(self, res: dict, alarm: dict) -> tuple[float | None, str, str, str | None]:
        """Return (value, explanation, source, needs).

        source is iac | answer | evidence | derived | definition. Nothing is guessed: when the answer a
        rule needs is missing, value is None and needs names the question that would unlock the alarm."""
        t = alarm["threshold"]
        if not isinstance(t, dict):
            raise ValueError(f"{res['kind']}/{alarm['id']}: bare threshold numbers are not allowed; use a rule")
        rule = t.get("rule")
        p = res["props"]

        def src(qid: str) -> str:
            return "evidence" if (self.answers.get("_sources") or {}).get(qid) else "answer"

        if rule == "static":
            if t.get("basis") != "definition":
                raise ValueError(f"{res['kind']}/{alarm['id']}: a static threshold must be a definition")
            return float(t["value"]), t["why"], "definition", None
        if rule == "iac_prop":
            v = p.get(t["prop"])
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                return None, f"{t['prop']} (not readable from the IaC or manifests)", "", None
            return float(v), f"{v}, the {t.get('why') or t['prop']}", "iac", None
        if rule == "count":
            return float(t.get("value", 0)), t.get("why", "any occurrence"), "definition", None
        if rule == "queue_staleness":
            secs = self.answer_for("queue_staleness", "seconds", res)
            if secs is None and isinstance(self.answers.get("queue_staleness"), (int, float)):
                secs = self.answers["queue_staleness"]
            if secs is None:
                return None, "how old a message may get before someone notices", "", "queue_staleness"
            return (
                float(secs),
                f"oldest message older than {secs}s (your staleness answer{self.cited('queue_staleness')})",
                src("queue_staleness"),
                None,
            )
        if rule == "stream_staleness":
            secs = self.answer_for("queue_staleness", "seconds", res)
            if secs is None:
                return None, "how far behind its stream the function may fall", "", "queue_staleness"
            return (
                float(secs) * 1000,
                f"records older than {secs}s (your staleness answer{self.cited('queue_staleness')})",
                src("queue_staleness"),
                None,
            )
        if rule == "limit_pct":
            pct = self.answer_for("capacity_limits", "limit_warning_pct", res)
            limit = t["limit"]
            if limit == "timeout":
                timeout = p.get("timeout_s")
                if not isinstance(timeout, (int, float)):
                    return None, "the function timeout (not readable from the IaC)", "", None
                if pct is None:
                    return None, "how close to the timeout to warn", "", "capacity_limits"
                val = round(float(timeout) * 1000 * pct / 100)
                return (
                    float(val),
                    f"{pct}% of the {timeout}s timeout in the IaC (your limit answer{self.cited('capacity_limits')})",
                    "derived",
                    None,
                )
            if limit == "reserved_concurrency":
                rc = p.get("reserved_concurrency")
                if not rc:
                    return None, "no reserved concurrency", "", None
                if pct is None:
                    return None, "how close to reserved concurrency to warn", "", "capacity_limits"
                return float(int(rc * pct / 100)), f"{pct}% of reserved concurrency {rc} from the IaC", "derived", None
            if limit == "storage":
                gb = p.get("allocated_storage_gb")
                if not isinstance(gb, (int, float)):
                    return None, "allocated storage (not readable from the IaC)", "", None
                if pct is None:
                    return None, "how full the disk may get before a warning", "", "capacity_limits"
                free = max(0.0, 100 - float(pct))
                return (
                    float(int(gb * 1024**3 * free / 100)),
                    f"less than {free:g}% of the {gb} GiB allocated in the IaC is free ({pct}% used, your limit answer)",
                    "derived",
                    None,
                )
            if limit == "retention":
                ret = p.get("retention_s")
                if not isinstance(ret, (int, float)):
                    return None, "the queue's retention period (not readable from the IaC)", "", None
                if pct is None:
                    return None, "how close to the retention period to warn", "", "capacity_limits"
                return (
                    float(int(ret * pct / 100)),
                    f"{pct}% of the {int(ret)}s retention period in the IaC (messages are deleted after it)",
                    "derived",
                    None,
                )
            raise ValueError(f"unknown limit {limit}")
        if rule == "saturation":
            key = f"{t['resource']}_pct"
            pct = self.answer_for("capacity_limits", key, res)
            if pct is None:
                return None, f"the {t['resource']} level where users start to feel it", "", "capacity_limits"
            return (
                float(pct),
                f"{pct}% {t['resource']}, where you said users start to feel it{self.cited('capacity_limits')}",
                src("capacity_limits"),
                None,
            )
        if rule == "db_latency":
            ms = self.answer_for("capacity_limits", "db_read_latency_ms", res)
            if ms is None:
                return None, "the read latency that is too slow for this database", "", "capacity_limits"
            return (
                float(ms) * t.get("scale", 1),
                f"{ms} ms per read, your answer{self.cited('capacity_limits')}",
                src("capacity_limits"),
                None,
            )
        if rule == "replica_lag_rpo":
            rpo_min = self.answer_for("rto_rpo", "rpo_minutes", res)
            if rpo_min is None:
                return None, "how much data you can lose (RPO)", "", "rto_rpo"
            val = max(30, int(rpo_min * 60 * 0.5))
            return float(val), f"half of the {rpo_min}-minute RPO, so lag is caught before it exceeds it", "derived", None
        if rule in ("error_rate_pct", "client_error_rate_pct"):
            scale = float(t.get("scale", 1))
            key = "error_rate_pct" if rule == "error_rate_pct" else "client_error_rate_pct"
            base = self.answer_for("traffic_shape", key, res)
            if base is not None:
                val = max(float(base) * 3, 0.1)
                return (
                    round(val * scale, 6),
                    f"3x your normal {'error' if key == 'error_rate_pct' else 'client error'} rate of {base}%",
                    "derived",
                    None,
                )
            if rule == "error_rate_pct":
                slo = self.slo_for(res)
                if slo:
                    budget = 100.0 - slo
                    val = round(BURN_RATES[0]["factor"] * budget * self.window_scale(), 4)
                    return round(val * scale, 6), f"the fast burn rate of your {slo}% SLO", "derived", None
            what = "normal error rate" if key == "error_rate_pct" else "normal client (4xx) error rate"
            return None, f"your {what} or an availability SLO", "", "traffic_shape"
        if rule == "async_failure_rate":
            pct = self.answer_for("async_failures", "failure_rate_pct", res)
            if pct is None:
                return None, "the acceptable failure rate", "", "async_failures"
            return float(pct), f"{pct}% failure rate (your answer{self.cited('async_failures')})", src("async_failures"), None
        if rule == "latency_target":
            ms = self._journey_latency(res)
            if ms is None:
                return None, "a latency target for this entry point", "", "journeys"
            return float(ms) * float(t.get("scale", 1)), f"latency target {ms} ms from your SLO answer", "answer", None
        raise ValueError(f"unknown threshold rule {rule}")

    def window_days(self) -> int:
        return SLO_WINDOW_DAYS.get(str(self.answers.get("slo_window") or ""), 30)

    def window_scale(self) -> float:
        """Burn-rate factors are defined for a 30-day window; a shorter window spends the same share faster."""
        return self.window_days() / 30

    def slo_for(self, res: dict) -> float | None:
        """The availability SLO of a journey on this resource, or on the API that routes to it."""
        labels = {res["label"], res.get("name")}
        apis = {self.ids[rt["api"]]["label"] for rt in self.inv["routes"] if rt.get("target") == res["id"] and rt["api"] in self.ids}
        for j in self.answers.get("journeys") or []:
            if j.get("availability_pct") is not None and (j.get("entrypoint") in labels or j.get("entrypoint") in apis):
                return float(j["availability_pct"])
        return None

    def _journey_latency(self, res: dict) -> float | None:
        for j in self.answers.get("journeys") or []:
            if j.get("entrypoint") in (res["label"], res["name"]):
                return j.get("latency_ms", j.get("latency_p99_ms"))
        return None

    # ---- windows ----

    def caller_has_slo(self, res: dict) -> bool:
        apis = {rt["api"] for rt in self.inv["routes"] if rt.get("target") == res["id"]}
        return any(self.ids[a]["label"] in self.slo_resources() for a in apis if a in self.ids)

    def slo_resources(self) -> set[str]:
        return {j.get("entrypoint") for j in self.answers.get("journeys") or []}

    def windows(self, alarm: dict, res: dict | None = None) -> tuple[int, int, int]:
        period = int(alarm["period"])
        if alarm.get("period_from") == "schedule" and res is not None:
            period = schedule_period(res["props"].get("schedule"))
        evals = int(alarm["evaluation_periods"])
        dta = int(alarm.get("datapoints_to_alarm", evals))
        shape = _get(self.answers, "traffic_shape.shape", "steady")
        if shape == "spiky" and alarm.get("signal") in ("errors", "latency") and evals >= 3:
            dta = max(1, int(round(evals * 0.6)))
        rto_min = _get(self.answers, "rto_rpo.rto_minutes")
        if alarm.get("rto_bound") and rto_min is not None:
            rto_s = rto_min * 60
            max_window = max(300, rto_s // 4)
            while period * evals > max_window and evals > 1:
                evals -= 1
            dta = min(dta, evals)
        return period, evals, dta

    # ---- main ----

    def design(self) -> dict:
        alerts, dashboards, skipped = [], [], []
        envs = self.alerting_envs()
        existing = {
            (a.get("namespace"), a.get("metric"), t): a for a in self.inv.get("existing_alarms") or [] for t in a.get("targets") or []
        }
        external = self.external_alerts()
        # A Terraform module often names the cluster, its instances and its alarms the same. Where two watched
        # resources share a label, alert titles and ids carry the kind too, so they stay unique and readable.
        watched = [r for r in self.inv["resources"] if r["kind"] in self.mmap["kinds"]]
        seen: dict[str, int] = {}
        for r in watched:
            seen[r["label"]] = seen.get(r["label"], 0) + 1
        shared = {label for label, n in seen.items() if n > 1}
        same_kind: dict[tuple[str, str], int] = {}
        for r in watched:
            same_kind[(r["kind"], r["label"])] = same_kind.get((r["kind"], r["label"]), 0) + 1

        seen_metric: dict[tuple, tuple[str, str]] = {}
        for res in self.inv["resources"]:
            spec = self.mmap["kinds"].get(res["kind"])
            if not spec:
                continue
            names = _res_names(res)
            if not predicate.evaluate(spec.get("applies_when"), names):
                continue
            dims = self.dims(res, spec)
            metrics = [dict(m) for m in spec.get("dashboard") or [] if predicate.evaluate(m.get("applies_when"), names)]
            for m in metrics:
                found = self.on_existing_dashboard(spec["namespace"], m["metric"], dims, res.get("name"))
                if found:
                    m["existing"] = found
            dashboards.append(
                {
                    "resource": res["label"],
                    "resource_id": res["id"],
                    "kind": res["kind"],
                    "title": self.kind_title(res["kind"]),
                    "group": self.kind_group(res["kind"])["id"],
                    "namespace": spec["namespace"],
                    "dims": dims,
                    "metrics": metrics,
                }
            )
            for alarm in spec.get("alarms") or []:
                if not predicate.evaluate(alarm.get("applies_when"), names):
                    continue
                key = (spec["namespace"], alarm["metric"], res["id"])
                if key in existing:
                    skipped.append(
                        {
                            "resource": res["label"],
                            "alarm": alarm["id"],
                            "metric": alarm["metric"],
                            "resource_id": res["id"],
                            "why": "an alarm on this metric already exists in your IaC",
                        }
                    )
                    value, why, _, _ = self.threshold(res, alarm)
                    self.existing_matches.append(
                        {"existing": existing[key], "resource": res, "alarm": alarm, "threshold": value, "threshold_why": why}
                    )
                    continue
                ext = self.external_match(external, res, alarm)
                if ext and self.external_mode == "complement":
                    skipped.append(
                        {
                            "resource": res["label"],
                            "alarm": alarm["id"],
                            "metric": alarm["metric"],
                            "resource_id": res["id"],
                            "why": f"already alerted outside the IaC ({ext}, from your answer)",
                        }
                    )
                    continue
                if envs is not None and res.get("env") and res["env"] not in envs:
                    skipped.append(
                        {
                            "resource": res["label"],
                            "alarm": alarm["id"],
                            "metric": alarm["metric"],
                            "resource_id": res["id"],
                            "why": f"environment {res['env']} is dashboards-only",
                        }
                    )
                    continue
                value, why, source, needs = self.threshold(res, alarm)
                if value is None:
                    if needs:
                        self.waiting.append(
                            {
                                "resource": res["label"],
                                "resource_id": res["id"],
                                "alarm": alarm["id"],
                                "title": alarm["title"].format(resource=res["label"]),
                                "metric": alarm["metric"],
                                "needs": needs,
                                "why": f"needs {why}",
                            }
                        )
                    continue
                # Two resources can share one metric series (schedules in one EventBridge Scheduler group): alarm it once.
                concrete = all(v.get("value") and not v.get("param") for v in dims.values())
                same = (
                    res.get("unit"),
                    spec["namespace"],
                    alarm["metric"],
                    json.dumps({k: v.get("value") for k, v in dims.items()}, sort_keys=True),
                )
                if concrete and same in seen_metric and seen_metric[same][0] != res["id"]:
                    skipped.append(
                        {
                            "resource": res["label"],
                            "alarm": alarm["id"],
                            "metric": alarm["metric"],
                            "resource_id": res["id"],
                            "why": f"shares the same metric and dimensions with {seen_metric[same][1]}, which already alarms on it",
                        }
                    )
                    continue
                if concrete:
                    seen_metric.setdefault(same, (res["id"], res["label"]))
                severity = alarm.get("severity", "ticket")
                if alarm["id"] == "dlq_depth" or alarm.get("severity_from") == "dlq_owner":
                    severity = self.answers.get("dlq_owner", "ticket")
                if alarm.get("severity_from") == "scheduled_jobs":
                    severity = _get(self.answers, "scheduled_jobs.missed_run", "ticket")
                if alarm.get("superseded_by_caller_slo") and self.caller_has_slo(res):
                    skipped.append(
                        {
                            "resource": res["label"],
                            "alarm": alarm["id"],
                            "metric": alarm["metric"],
                            "resource_id": res["id"],
                            "why": "behind an API whose journey SLO alerts already catch this as user-facing errors or latency",
                        }
                    )
                    continue
                if alarm.get("superseded_by_slo") and res["label"] in self.slo_resources():
                    skipped.append(
                        {
                            "resource": res["label"],
                            "alarm": alarm["id"],
                            "metric": alarm["metric"],
                            "resource_id": res["id"],
                            "why": "covered by the journey SLO alerts on this entry point",
                        }
                    )
                    continue
                if self.criticality == "low" and severity == "page" and alarm.get("class") != "symptom" and not alarm.get("imminent"):
                    severity = "ticket"
                severity = self.route(severity, alarm.get("signal", "errors"))
                period, evals, dta = self.windows(alarm, res)
                named = f"{self.kind_title(res['kind'])} {res['label']}" if res["label"] in shared else res["label"]
                if same_kind[(res["kind"], res["label"])] > 1 and res.get("unit"):
                    named += f" [{res['unit']}]"  # the same name in two Terragrunt units, for example one per region
                alerts.append(
                    {
                        "id": f"{_slug(res['label'])}-{alarm['id'].replace('_', '-')}",
                        "title": alarm["title"].format(resource=named),
                        "resource": res["label"],
                        "resource_id": res["id"],
                        "unit": res.get("unit"),
                        "retire_external": ext if ext and self.external_mode == "replace" else None,
                        "kind": res["kind"],
                        "type": alarm.get("type", "metric"),
                        "namespace": spec["namespace"],
                        "metric": alarm["metric"],
                        "stat": alarm["stat"],
                        "denominator": alarm.get("denominator"),
                        "dims": dims,
                        "period": period,
                        "evaluation_periods": evals,
                        "datapoints_to_alarm": dta,
                        "comparison": alarm["comparison"],
                        "threshold": value,
                        "threshold_why": why,
                        "threshold_source": source,
                        "needs_review": False,
                        "treat_missing_data": alarm.get("treat_missing_data", "notBreaching"),
                        "severity": severity,
                        "class": alarm.get("class", "cause"),
                        "signal": alarm.get("signal", "errors"),
                        "priority": alarm.get("priority", 2),
                        "reason": alarm["reason"],
                        "action": alarm["action"],
                        "source": alarm.get("source") or spec.get("source"),
                        "aws_recommended": bool(alarm.get("aws_recommended")),
                    }
                )

        order = [g["id"] for g in self.display.get("groups") or []]
        dashboards.sort(key=lambda d: (order.index(d["group"]) if d["group"] in order else len(order), d["kind"], d["resource"]))
        # Ids name the CloudWatch alarm and key the user's overrides, so they change only where two would collide.
        taken: dict[str, int] = {}
        for a in alerts:
            taken[a["id"]] = taken.get(a["id"], 0) + 1
        for a in alerts:
            if taken[a["id"]] > 1:
                base = _slug(a["resource"])
                a["id"] = f"{base}-{a['kind'].replace('_', '-')}{a['id'][len(base) :]}"
        seen_ids: dict[str, int] = {}
        for a in alerts:  # same kind and label twice: name the unit (Terragrunt) or number them
            seen_ids[a["id"]] = seen_ids.get(a["id"], 0) + 1
            if seen_ids[a["id"]] > 1:
                a["id"] = f"{a['id']}-{_slug(a['unit']) if a.get('unit') else seen_ids[a['id']]}"
        alerts.extend(self.slo_alerts())
        alerts = self.apply_overrides(alerts)
        if len(self.inv.get("regions") or []) > 1:
            self.notes.append(
                f"The input spans {len(self.inv['regions'])} regions ({', '.join(self.inv['regions'])}). Dashboards and alarms are "
                f"built for {self.inv['regions'][0]} only; run gaugeloom once per region for the others."
            )
        if not self.inv.get("regions"):
            self.notes.append(
                "The IaC does not pin a region (normal for CloudFormation and CDK). YACE and the standalone dashboard use us-east-1 until you pass --region or edit prometheus/yace.yaml; the CloudWatch stack uses the region you deploy it to."
            )
        kept, dropped = self.apply_budget(alerts)
        t2 = self.tier2()
        journeys = self.journeys()
        result = {
            "schema_version": 1,
            "stack": self.stack_name(),
            "region": (self.inv.get("regions") or [None])[0],
            "env": (self.inv.get("environments") or [None])[0] if len(self.inv.get("environments") or []) == 1 else None,
            "criticality": self.criticality,
            "oncall": self.oncall,
            "alert_budget": self.alert_budget,
            "platform": self.platform,
            "outputs": self.outputs,
            "overrides": self.overrides,
            "grafana_datasource": _get(self.answers, "tooling.grafana_datasource", "cloudwatch"),
            "notify": _get(self.answers, "tooling.notify", [{"type": "email", "target": None}]),
            "journeys": [j for j in journeys if j["availability_pct"] is not None],
            "service_levels": self.service_levels(),
            "alerts": kept,
            "dropped_for_budget": dropped,
            "waiting": self.waiting,
            "skipped": skipped,
            "dashboards": dashboards,
            "groups": [{k: g.get(k, "") for k in ("id", "title", "sub")} for g in self.display.get("groups") or []],
            "existing_dashboards": [
                {"name": d.get("name"), "id": d.get("id"), "widgets": d.get("widgets") or []}
                for d in (self.inv.get("observability") or {}).get("dashboards") or []
            ],
            "coverage": self.coverage(dashboards),
            "tier2": t2,
            "params": self.params,
            "risks": self.risks(),
            "assumptions": self.assumptions,
            "notes": self.notes,
            "inferred_from_iac": questions.inferred(self.facts),
            "answers": {k: v for k, v in self.answers.items() if not k.startswith("_")},
            "iac_format": (self.inv.get("source") or {}).get("format"),
            "integration": self.integration,
            "existing": {
                "found": self.facts["has_existing_observability"],
                "summary": self.facts["subjects"]["existing_obs"],
                "tools": self.facts["existing_tools"],
                "outside_iac": _get(self.answers, "observability_outside_iac.tools", []) or [],
                "external_mode": self.external_mode,
            },
        }
        result["naming"] = conventions.naming(self.inv, result["stack"])
        result["layout"] = (self.inv.get("source") or {}).get("layout")
        result["units"] = (self.inv.get("source") or {}).get("units") or []
        result["improvements"] = improve.build(self, result)
        return result

    # ---- display, coverage and existing dashboards ----

    @property
    def display(self) -> dict:
        return self.mmap.get("display") or {}

    def kind_title(self, kind: str) -> str:
        return (self.display.get("titles") or {}).get(kind) or kind.replace("_", " ")

    def kind_group(self, kind: str) -> dict:
        for g in self.display.get("groups") or []:
            if kind in g.get("kinds", []):
                return g
        return {"id": "other", "title": "Other", "sub": ""}

    def on_existing_dashboard(self, namespace: str, metric: str, dims: dict, name: str | None = None) -> dict | None:
        """The existing dashboard widget that already graphs this metric for this resource, if any.

        A series matches when namespace and metric are equal and every dimension both sides name has
        the same value (at least one must overlap). A SEARCH() series matches when its search text
        names the resource or one of its known dimension values.
        """
        known = {k: d["value"] for k, d in dims.items() if d.get("value") and not d.get("param")}
        needles = [str(v) for k, v in known.items() if k not in ("Role", "Rule", "Region", "Stage")] + ([name] if name else [])
        if not known and not name:
            return None
        for dash in (self.inv.get("observability") or {}).get("dashboards") or []:
            for w in dash.get("widgets") or []:
                for sr in w.get("series") or []:
                    if sr.get("namespace") != namespace or sr.get("metric") != metric:
                        continue
                    if sr.get("search"):
                        text = str(sr.get("search_text") or "")
                        hit = any(n in text for n in needles)
                    else:
                        shared = set(sr.get("dims") or {}) & set(known)
                        hit = bool(shared) and all(str(sr["dims"][k]) == str(known[k]) for k in shared)
                    if hit:
                        return {"dashboard": dash.get("name") or dash.get("id"), "widget": w.get("title") or ""}
        return None

    def coverage(self, dashboards: list[dict]) -> dict:
        """What the inventory read, what the design would watch, and what an alarm in the IaC covers today.

        `monitored` is about the design. `today` on each entry is about now: alarmed (an alarm that takes an
        action), silent (only alarms that notify nobody) or none."""
        # Unsupported types count as a match: an alarm on one of them says nothing about the resources listed here.
        known = self.inv["resources"] + (self.inv.get("unsupported") or [])
        today: dict[str, str] = {}
        unmatched = []
        for a in self.inv.get("existing_alarms") or []:
            hits = _alarm_resources(a, known)
            for r in hits:
                if today.get(r["id"]) != "alarmed":
                    today[r["id"]] = "alarmed" if a.get("has_actions") else "silent"
            if not hits:
                name = a.get("name")
                unmatched.append(
                    {
                        "name": a["id"] if not name or is_unresolved(name) else name,
                        "namespace": a.get("namespace"),
                        "metric": a.get("metric"),
                    }
                )
        watched = {d["resource_id"] for d in dashboards}
        not_monitored = self.mmap.get("not_monitored") or {}
        monitored, left_out = [], []
        for res in self.inv["resources"]:
            entry = {"resource": res["label"], "kind": res["kind"], "title": self.kind_title(res["kind"])}
            if res["id"] in watched:
                monitored.append({**entry, "resource_id": res["id"], "today": today.get(res["id"], "none")})
                continue
            spec = self.mmap["kinds"].get(res["kind"])
            if spec:
                why = spec.get("skip_reason") or "left out by its conditions in the metric map"
            else:
                why = not_monitored.get(res["kind"]) or "no entry in the metric map yet"
            left_out.append({**entry, "why": why})
        return {
            "read": dict(self.inv.get("read") or {}),
            "monitored": monitored,
            "unmatched_alarms": sorted(unmatched, key=lambda a: a["name"]),
            "left_out": left_out,
            "unsupported": [{"id": u["id"], "type": u["source_type"]} for u in self.inv.get("unsupported") or []],
        }

    # ---- where dashboards live, and the user's edits ----

    @property
    def platform(self) -> str:
        if self.facts["has_amg"]:
            return "amg"
        return str(self.answers.get("dashboard_home") or "cloudwatch")

    @property
    def outputs(self) -> list[str]:
        outs = list(_get(self.answers, "tooling.outputs", ["cloudwatch", "grafana"]))
        # The dashboard_home answer wins, so the two answers can never contradict.
        need = "cloudwatch" if self.platform == "cloudwatch" else "grafana"
        return outs if need in outs else outs + [need]

    def apply_overrides(self, alerts: list[dict]) -> list[dict]:
        """The user's edits (overrides.yaml): learned rules first, then per-alert edits. Edited alerts
        are exempt from the budget. Only threshold, severity and disabled can change, so an edit can
        never introduce a metric name the map has not verified."""
        ov = self.overrides or {}
        out = []
        for a in alerts:
            for rule in ov.get("rules") or []:
                if rule.get("kind") == a["kind"] and rule.get("metric") == a.get("metric") and a["type"] == "metric":
                    if rule.get("threshold_scale"):
                        a["threshold"] = round(a["threshold"] * float(rule["threshold_scale"]), 4)
                        a["user_set"] = True
                    if rule.get("severity"):
                        a["severity"], a["user_set"] = rule["severity"], True
            edit = (ov.get("alerts") or {}).get(a["id"]) or {}
            if edit.get("disabled"):
                self.notes.append(f"{a['title']}: turned off by you (overrides.yaml)")
                continue
            if edit.get("threshold") is not None and a["type"] == "metric":
                a["threshold"], a["threshold_why"], a["needs_review"] = float(edit["threshold"]), "set by you", False
                a["user_set"] = True
            if edit.get("severity") in ("page", "ticket", "digest"):
                a["severity"], a["user_set"] = edit["severity"], True
            out.append(a)
        return out

    # ---- existing observability ----

    @property
    def integration(self) -> str:
        default = "existing_iac" if self.facts["has_existing_observability"] else "separate_stack"
        return str(self.answers.get("integration") or default)

    @property
    def external_mode(self) -> str:
        return str(_get(self.answers, "external_coverage.mode", "complement"))

    def external_alerts(self) -> list[tuple[str, str, str]]:
        """(resource, metric, original text) for alerts the user already runs outside the IaC."""
        if not _get(self.answers, "observability_outside_iac.exists", False):
            return []
        out = []
        for entry in _get(self.answers, "external_coverage.alerts", []) or []:
            text = str(entry)
            resource, _, metric = text.rpartition(":")
            out.append((resource.strip().lower() or "*", metric.strip().lower(), text))
        return out

    @staticmethod
    def external_match(external: list[tuple[str, str, str]], res: dict, alarm: dict) -> str | None:
        names = {str(res["label"]).lower(), str(res.get("name") or "").lower()}
        for resource, metric, text in external:
            if metric == alarm["metric"].lower() and (resource == "*" or resource in names):
                return text
        return None

    def stack_name(self) -> str:
        labels = [r["label"] for r in self.inv["resources"]]
        env = (self.inv.get("environments") or [""])[0]
        common = Path(*[p for p in [env] if p]).name if env else ""
        return _slug(common or (labels[0] if labels else "stack")) or "stack"

    # ---- SLO journeys ----

    def journeys(self) -> list[dict]:
        out = []
        for j in self.answers.get("journeys") or []:
            res = next((r for r in self.inv["resources"] if j.get("entrypoint") in (r["label"], r["name"])), None)
            if not res:
                self.notes.append(
                    f"journey '{j.get('name')}' names entry point {j.get('entrypoint')!r}, which is not in the inventory; skipped"
                )
                continue
            spec = self.mmap["kinds"].get(res["kind"], {})
            slo = spec.get("slo")
            if not slo:
                self.notes.append(f"journey '{j.get('name')}': no SLO metrics mapped for {res['kind']}; skipped")
                continue
            out.append(
                {
                    "name": j.get("name") or res["label"],
                    "resource": res["label"],
                    "resource_id": res["id"],
                    "kind": res["kind"],
                    "namespace": spec["namespace"],
                    "dims": self.dims(res, spec),
                    "availability_pct": float(j["availability_pct"]) if j.get("availability_pct") is not None else None,
                    "latency_ms": j.get("latency_ms", j.get("latency_p99_ms")),
                    "latency_pct": j.get("latency_pct", 99 if j.get("latency_p99_ms") is not None else None),
                    "latency_stat": f"p{float(j.get('latency_pct') or 99):g}",
                    "routes": j.get("routes") or [],
                    "slo": slo,
                }
            )
        return out

    def burn_severity(self, base: str) -> str:
        policy = self.answers.get("error_budget_policy")
        if policy == "report_only":
            base = "ticket"
        sev = self.route(base, "errors")
        if self.criticality == "low" and sev == "page":
            sev = "ticket"
        return sev

    def slo_alerts(self) -> list[dict]:
        alerts = []
        days = self.window_days()
        scale = self.window_scale()
        freeze = (
            " If the budget is spent, freeze feature deploys until it recovers (your error budget policy)."
            if self.answers.get("error_budget_policy") == "freeze_deploys"
            else ""
        )
        for j in self.journeys():
            if j["availability_pct"] is None:
                self.waiting.append(
                    {
                        "resource": j["resource"],
                        "resource_id": j["resource_id"],
                        "alarm": "slo_burn",
                        "title": f"{j['name']}: error budget burn",
                        "metric": None,
                        "needs": "journeys",
                        "why": "needs an availability SLO for this journey",
                    }
                )
            else:
                budget = (100.0 - j["availability_pct"]) / 100.0
                for br in BURN_RATES:
                    factor = round(br["factor"] * scale, 2)
                    threshold = round(factor * budget * 100, 4)
                    sev = self.burn_severity(br["severity"])
                    spent = "2%" if br["severity"] == "page" else "5%"
                    hours = br["long_s"] // 3600
                    alerts.append(
                        {
                            "id": f"{_slug(j['resource'])}-slo-burn-{'fast' if br['severity'] == 'page' else 'slow'}",
                            "title": f"{j['name']}: error budget burning {factor}x too fast",
                            "resource": j["resource"],
                            "resource_id": j["resource_id"],
                            "kind": j["kind"],
                            "type": "slo_burn",
                            "namespace": j["namespace"],
                            "dims": j["dims"],
                            "slo": j["slo"],
                            "availability_pct": j["availability_pct"],
                            "long_window_s": br["long_s"],
                            "short_window_s": br["short_s"],
                            "burn_factor": factor,
                            "threshold": threshold,
                            "threshold_why": f"error ratio above {threshold}% in both the {hours}h and {br['short_s'] // 60}m windows "
                            f"spends {spent} of a {days}-day budget in {hours} hour{'s' if hours > 1 else ''} for a {j['availability_pct']}% SLO",
                            "threshold_source": "derived",
                            "needs_review": False,
                            "comparison": "GreaterThanThreshold",
                            "severity": sev,
                            "class": "symptom",
                            "signal": "errors",
                            "priority": 0,
                            "reason": f"Users of '{j['name']}' are getting errors fast enough to exhaust the error budget.",
                            "action": "Check the latest deploy first and roll back if it correlates; then follow the failing dependency on the dashboard's top row."
                            + freeze,
                            "source": "https://sre.google/workbook/alerting-on-slos/",
                            "aws_recommended": False,
                        }
                    )
            if j.get("latency_ms") and j.get("latency_pct") and j["slo"].get("latency_metric"):
                sev = self.route("page" if self.criticality == "high" else "ticket", "latency")
                pct = j["latency_pct"]
                stat = f"p{pct:g}" if isinstance(pct, (int, float)) else f"p{pct}"
                alerts.append(
                    {
                        "id": f"{_slug(j['resource'])}-slo-latency",
                        "title": f"{j['name']}: {stat} latency above {j['latency_ms']} ms",
                        "resource": j["resource"],
                        "resource_id": j["resource_id"],
                        "kind": j["kind"],
                        "type": "metric",
                        "namespace": j["namespace"],
                        "metric": j["slo"]["latency_metric"],
                        "stat": stat,
                        "dims": j["dims"],
                        "period": 300,
                        "evaluation_periods": 3,
                        "datapoints_to_alarm": 3,
                        "comparison": "GreaterThanThreshold",
                        "threshold": float(j["latency_ms"]) * float(j["slo"].get("latency_scale", 1)),
                        "threshold_why": f"your target: {pct:g}% of requests under {j['latency_ms']} ms, held for 15 minutes",
                        "threshold_source": "answer",
                        "needs_review": False,
                        "treat_missing_data": "notBreaching",
                        "severity": sev,
                        "class": "symptom",
                        "signal": "latency",
                        "priority": 0,
                        "reason": f"Users of '{j['name']}' wait longer than the target you set.",
                        "action": "Compare with the last deploy and the downstream latency panels (database, functions) to find the slow hop.",
                        "source": j["slo"].get("source"),
                        "aws_recommended": False,
                    }
                )
        return alerts

    def service_levels(self) -> dict:
        """SLI, SLO and SLA per journey, with the checks between them. Shown in the report and design.json."""
        sla = self.answers.get("sla") if isinstance(self.answers.get("sla"), dict) else {}
        sla_pct = sla.get("availability_pct") if sla.get("exists") else None
        days = self.window_days()
        out = []
        warnings = []
        for j in self.journeys():
            errors = " + ".join(e["metric"] for e in j["slo"].get("errors") or [])
            total = (j["slo"].get("total") or {}).get("metric")
            item = {
                "journey": j["name"],
                "entrypoint": j["resource"],
                "sli": {
                    "availability": (
                        f"good requests / all requests at {j['resource']}, where bad = {errors} and all = {total}"
                        if errors and total
                        else f"share of requests at {j['resource']} without a server error (1 - average of {errors})"
                        if errors
                        else None
                    ),
                    "latency": f"share of requests at {j['resource']} faster than {j['latency_ms']} ms ({j['slo'].get('latency_metric')})"
                    if j.get("latency_ms")
                    else None,
                },
                "slo": {
                    "availability_pct": j["availability_pct"],
                    "latency": {"threshold_ms": j.get("latency_ms"), "pct": j.get("latency_pct")} if j.get("latency_ms") else None,
                    "window": self.answers.get("slo_window") or "rolling_30d (not answered)",
                    "error_budget_minutes": round((100 - j["availability_pct"]) / 100 * days * 24 * 60, 1)
                    if j["availability_pct"] is not None
                    else None,
                },
                "sla": {k: sla.get(k) for k in ("availability_pct", "window", "measured_by", "penalty")} if sla.get("exists") else None,
            }
            if sla_pct is not None and j["availability_pct"] is not None and j["availability_pct"] <= float(sla_pct):
                w = (
                    f"{j['name']}: the SLO of {j['availability_pct']}% is not stricter than the SLA of {sla_pct}%, so the contract "
                    "is breached before any SLO alert warns you. Set the SLO above the SLA."
                )
                item["warning"] = w
                warnings.append(w)
            out.append(item)
        if sla_pct is not None and not out:
            warnings.append(f"You have an SLA of {sla_pct}% but no journey with an SLO, so nothing warns before it is breached.")
        self.notes.extend(warnings)
        policy = self.answers.get("error_budget_policy")
        return {"journeys": out, "sla": sla or None, "window_days": days, "error_budget_policy": policy, "warnings": warnings}

    # ---- budget ----

    def apply_budget(self, alerts: list[dict]) -> tuple[list[dict], list[dict]]:
        sev_rank = {"page": 0, "ticket": 1, "digest": 2}
        # A journey's latency alert supersedes the per-resource latency cause alert on the same metric.
        slo_metrics = {(a["resource"], a.get("metric")) for a in alerts if a["id"].endswith("slo-latency")}
        alerts = [
            a
            for a in alerts
            if a["id"].endswith("slo-latency") or (a["resource"], a.get("metric")) not in slo_metrics or a["signal"] != "latency"
        ]
        ordered = sorted(
            alerts,
            key=lambda a: (sev_rank[a["severity"]], a["class"] != "symptom", a["priority"], not a["aws_recommended"], a["id"]),
        )
        notifying = [a for a in ordered if a["severity"] != "digest"]
        digest = [a for a in ordered if a["severity"] == "digest"]
        forced = [a for a in notifying if a.get("user_set")]  # the user's edits are never dropped
        rest = [a for a in notifying if not a.get("user_set")]
        room = max(0, self.alert_budget - len(forced))
        kept = forced + rest[:room] + digest
        notifying = rest
        dropped = [
            {
                "id": a["id"],
                "title": a["title"],
                "severity": a["severity"],
                "why": f"over the alert budget of {self.alert_budget}; kept on the dashboard",
            }
            for a in notifying[room:]
        ]
        kept.sort(key=lambda a: (sev_rank[a["severity"]], a["resource"], a["id"]))
        return kept, dropped

    # ---- Tier 2 ----

    def tier2(self) -> list[dict]:
        size = self.answers.get("budget", "small")
        limit = TIER2_BUDGET.get(size, 3)
        if self.criticality == "low":
            limit = min(limit, 3)
        cands = tier2_candidates(self.inv, self.mmap)
        if "dependencies" in self.answers and self.answers["dependencies"]:
            for dep in self.answers["dependencies"]:
                cands.append(
                    {
                        "name": f"dependency_errors_{_slug(dep).replace('-', '_')}",
                        "resource": dep,
                        "kind": "external",
                        "emit": "EMF from the calling code: count of failed calls and call latency, dimension Dependency",
                        "cost": "low",
                        "priority": 1,
                        "reason": f"{dep} is outside your IaC; its failures look like your errors.",
                        "suggested_alert": f"{dep} error rate above the rate you agree with its owner, for 10 minutes (ticket)",
                    }
                )
        cands.sort(
            key=lambda t: (
                t.get("priority", 2),
                {"low": 0, "medium": 1, "high": 2}.get(t.get("cost", "medium"), 1),
                t["resource"],
                t["name"],
            )
        )
        chosen = cands[:limit]
        for c in chosen:
            c["status"] = "suggested (not alerting until you accept it)"
        return chosen

    # ---- risks ----

    def risks(self) -> list[str]:
        out = []
        for r in self.inv["resources"]:
            p = r["props"]
            if r["kind"] == "sqs_queue" and not p.get("is_dlq") and not p.get("has_dlq"):
                out.append(f"{r['label']}: no dead-letter queue, so a poison message retries until retention expires.")
            if r["kind"] == "rds_instance" and not p.get("multi_az") and not p.get("cluster_member"):
                out.append(f"{r['label']}: single-AZ; an AZ outage is downtime, not a failover.")
            if r["kind"] == "lambda_function" and p.get("invoked_async") and not p.get("has_dlq"):
                out.append(
                    f"{r['label']}: invoked asynchronously with no dead-letter queue or failure destination; dropped events are invisible."
                )
            if r["kind"] == "sqs_queue" and p.get("visibility_timeout_s") is not None:
                for rel in self.inv["relations"]:
                    if rel["from"] == r["id"] and rel["rel"] == "triggers":
                        fn = self.ids.get(rel["to"])
                        t = fn and fn["props"].get("timeout_s")
                        if (
                            isinstance(t, (int, float))
                            and isinstance(p["visibility_timeout_s"], (int, float))
                            and p["visibility_timeout_s"] < 6 * t
                        ):
                            out.append(
                                f"{r['label']}: visibility timeout {p['visibility_timeout_s']}s is under 6x the {fn['label']} timeout ({t}s), "
                                "which AWS recommends for Lambda event sources; messages can be processed twice."
                            )
        for u in self.inv.get("unresolved") or []:
            out.append(f"unresolved in IaC: {u} (filled from a stack parameter in the generated alarms)")
        for u in self.inv.get("unsupported") or []:
            out.append(f"{u['id']} ({u['source_type']}): no metric map entry yet; not monitored by this design")
        return out


def design(inv: dict, answers: dict, mmap: dict | None = None, alert_budget: int | None = None, overrides: dict | None = None) -> dict:
    return Designer(inv, answers, mmap, alert_budget, overrides).design()
