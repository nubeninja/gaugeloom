"""Render a design into CloudWatch, Prometheus (with YACE) and Grafana files plus a report.

Nothing here talks to AWS. Every file is plain text the user reviews and deploys themselves.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml

from . import conventions

STANDARD_STATS = {"SampleCount", "Average", "Sum", "Minimum", "Maximum"}
CW_OPS = {
    "GreaterThanThreshold": ">",
    "GreaterThanOrEqualToThreshold": ">=",
    "LessThanThreshold": "<",
    "LessThanOrEqualToThreshold": "<=",
}
TOPIC = {"page": "PageTopic", "ticket": "TicketTopic"}


class _Dumper(yaml.SafeDumper):
    """Writes repeated values out in full: CloudFormation does not support YAML aliases."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


SOURCE_LABEL = {
    "iac": "from your IaC",
    "answer": "your answer",
    "evidence": "from your documents",
    "derived": "worked out from your IaC and answers",
    "definition": "a rule, not a tuning choice",
}


def _str_presenter(dumper: yaml.SafeDumper, data: str) -> yaml.Node:
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str_presenter)


def dump_yaml(doc: Any) -> str:
    return yaml.dump(doc, Dumper=_Dumper, sort_keys=False, width=110, allow_unicode=True)


def _cfn_name(text: str) -> str:
    return "".join(p.capitalize() for p in re.split(r"[^A-Za-z0-9]+", text) if p)[:240]


# ---------------------------------------------------------------------------
# YACE naming (prometheus-community/yet-another-cloudwatch-exporter)
# ---------------------------------------------------------------------------


def prom_string(s: str) -> str:
    """Port of YACE's PromString: split lower->Upper and digit->Upper, keep acronym runs."""
    s = s.replace("%", "_percent")
    out = []
    for i, ch in enumerate(s):
        if ch.isupper() and i > 0 and (s[i - 1].islower() or s[i - 1].isdigit()):
            out.append("_")
        out.append(ch.lower())
    text = re.sub(r"[ ,\t/\\.\-:=@<>()]", "_", "".join(out))
    return text


def yace_metric(namespace: str, metric: str, stat: str) -> str:
    ns = namespace.lower()
    ns = ns[4:] if ns.startswith("aws/") else ns
    ns = prom_string(ns)
    prefix = "" if ns.startswith("aws") else "aws_"
    return f"{prefix}{ns}_{prom_string(metric)}_{prom_string(stat)}"


def prom_selector(dims: dict) -> str:
    parts = []
    for k, d in sorted(dims.items()):
        if d.get("value") and not d.get("param"):
            parts.append(f'dimension_{k}="{d["value"]}"')
        elif d.get("prom_regex"):
            parts.append(f'dimension_{k}=~"{d["prom_regex"]}"')
        elif d.get("param"):
            parts.append(f'dimension_{k}="${{{d["param"]}}}"')
    return "{" + ", ".join(parts) + "}"


def _dur(seconds: int) -> str:
    if seconds % 3600 == 0:
        return f"{seconds // 3600}h"
    if seconds % 60 == 0:
        return f"{seconds // 60}m"
    return f"{seconds}s"


# ---------------------------------------------------------------------------
# CloudWatch
# ---------------------------------------------------------------------------


def _cw_dims(dims: dict) -> list[dict]:
    out = []
    for k, d in dims.items():
        out.append({"Name": k, "Value": {"Ref": d["param"]} if d.get("param") else d["value"]})
    return out


def _metric_stat(namespace: str, metric: str, stat: str, dims: dict, period: int) -> dict:
    return {
        "Metric": {"Namespace": namespace, "MetricName": metric, "Dimensions": _cw_dims(dims)},
        "Period": period,
        "Stat": stat,
    }


def _description(a: dict) -> str:
    text = f"{a['reason']} First action: {a['action']} Threshold: {a['threshold_why']}. Severity: {a['severity']}."
    return text[:1024]


def naming(design: dict) -> dict:
    """Names, labels and tags for everything generated: the user's pattern, and the MadeUsing tag, never the tool's name."""
    return design.get("naming") or conventions.naming({"resources": [], "observability": {}}, design["stack"])


def _cfn_phys(nm: dict, key: str, words: tuple[str, ...], patch: bool) -> Any:
    """A physical name: `!Sub` on the user's own parameters in a patch when their names use them, else a plain string."""
    lead = nm["conventions"]["cfn"]["name_lead"]
    if patch and lead:
        return {"Fn::Sub": nm["separator"].join((lead, *words))}
    return nm["names"][key]


def cloudwatch_alarms(design: dict, patch: bool = False) -> dict:
    nm = naming(design)
    tags = conventions.cfn_tags(nm, patch)
    params: dict[str, dict] = {}
    for name, p in sorted(design["params"].items()):
        params[name] = {"Type": "String", "Description": p["description"][:255]}
        if p.get("default"):
            params[name]["Default"] = p["default"]
    params["AlertEmail"] = {"Type": "String", "Default": "", "Description": "Optional email subscribed to both alert topics"}

    resources: dict[str, Any] = {
        "PageTopic": {
            "Type": "AWS::SNS::Topic",
            "Properties": {"TopicName": _cfn_phys(nm, "page_topic", conventions.TOPIC_WORDS[0], patch), "Tags": copy.deepcopy(tags)},
        },
        "TicketTopic": {
            "Type": "AWS::SNS::Topic",
            "Properties": {"TopicName": _cfn_phys(nm, "ticket_topic", conventions.TOPIC_WORDS[1], patch), "Tags": copy.deepcopy(tags)},
        },
    }
    for topic in ("PageTopic", "TicketTopic"):
        resources[f"{topic}Email"] = {
            "Type": "AWS::SNS::Subscription",
            "Condition": "HasAlertEmail",
            "Properties": {"TopicArn": {"Ref": topic}, "Protocol": "email", "Endpoint": {"Ref": "AlertEmail"}},
        }

    for a in design["alerts"]:
        lid = _cfn_name(a["id"])
        actions = [{"Ref": TOPIC[a["severity"]]}] if a["severity"] in TOPIC else []
        if a["type"] == "slo_burn":
            children = []
            for which, window in (("Long", a["long_window_s"]), ("Short", a["short_window_s"])):
                cid = f"{lid}{which}"
                children.append(cid)
                resources[cid] = {
                    "Type": "AWS::CloudWatch::Alarm",
                    "Properties": {
                        "AlarmName": f"{a['id']}-{which.lower()}",
                        "AlarmDescription": f"Child of {a['id']} ({_dur(window)} window). No actions; the composite alarm notifies.",
                        "Metrics": _slo_metrics(a, window),
                        "EvaluationPeriods": 1,
                        "DatapointsToAlarm": 1,
                        "Threshold": a["threshold"],
                        "ComparisonOperator": "GreaterThanThreshold",
                        "TreatMissingData": "notBreaching",
                        "Tags": copy.deepcopy(tags),
                    },
                }
            resources[lid] = {
                "Type": "AWS::CloudWatch::CompositeAlarm",
                "Properties": {
                    "AlarmName": a["id"],
                    "AlarmDescription": _description(a),
                    "AlarmRule": {"Fn::Sub": f'ALARM("${{{children[0]}}}") AND ALARM("${{{children[1]}}}")'},
                    "AlarmActions": actions,
                    "OKActions": actions,
                    "Tags": copy.deepcopy(tags),
                },
            }
            continue
        props: dict[str, Any] = {
            "AlarmName": a["id"],
            "AlarmDescription": _description(a),
            "EvaluationPeriods": a["evaluation_periods"],
            "DatapointsToAlarm": a["datapoints_to_alarm"],
            "Threshold": a["threshold"],
            "ComparisonOperator": a["comparison"],
            "TreatMissingData": a.get("treat_missing_data", "notBreaching"),
            "AlarmActions": actions,
            "OKActions": actions,
            "Tags": copy.deepcopy(tags),
        }
        if a["type"] == "ratio":
            den = a["denominator"]
            props["Metrics"] = [
                {
                    "Id": "rate",
                    "Expression": "100 * FILL(errors, 0) / total",
                    "Label": f"{a['metric']} per 100 {den['metric']}",
                    "ReturnData": True,
                },
                {
                    "Id": "errors",
                    "MetricStat": _metric_stat(a["namespace"], a["metric"], a["stat"], a["dims"], a["period"]),
                    "ReturnData": False,
                },
                {
                    "Id": "total",
                    "MetricStat": _metric_stat(a["namespace"], den["metric"], den["stat"], a["dims"], a["period"]),
                    "ReturnData": False,
                },
            ]
        else:
            props.update({"Namespace": a["namespace"], "MetricName": a["metric"], "Dimensions": _cw_dims(a["dims"]), "Period": a["period"]})
            if a["stat"] in STANDARD_STATS:
                props["Statistic"] = a["stat"]
            else:
                props["ExtendedStatistic"] = a["stat"]
        resources[lid] = {"Type": "AWS::CloudWatch::Alarm", "Properties": props}

    resources["Dashboard"] = {
        "Type": "AWS::CloudWatch::Dashboard",
        "Properties": {
            "DashboardName": _cfn_phys(nm, "dashboard", conventions.DASHBOARD_WORDS, patch),
            "DashboardBody": {"Fn::Sub": json.dumps(cloudwatch_dashboard(design, cfn=True))},
            "Tags": copy.deepcopy(tags),
        },
    }
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": f"Alarms, alert topics and a dashboard for {design['stack']}: {len(design['alerts'])} alerts. Review before deploying.",
        "Parameters": params,
        "Conditions": {"HasAlertEmail": {"Fn::Not": [{"Fn::Equals": [{"Ref": "AlertEmail"}, ""]}]}},
        "Resources": resources,
        "Outputs": {
            "PageTopicArn": {"Value": {"Ref": "PageTopic"}, "Description": "Subscribe your pager (PagerDuty, Opsgenie) here"},
            "TicketTopicArn": {"Value": {"Ref": "TicketTopic"}, "Description": "Subscribe your ticket queue or chat channel here"},
        },
    }


def _slo_metrics(a: dict, window: int) -> list[dict]:
    slo = a["slo"]
    if slo["mode"] == "average_rate":
        e = slo["errors"][0]
        return [
            {"Id": "rate", "Expression": "100 * errors", "Label": "error ratio %", "ReturnData": True},
            {"Id": "errors", "MetricStat": _metric_stat(a["namespace"], e["metric"], e["stat"], a["dims"], window), "ReturnData": False},
        ]
    metrics = []
    terms = []
    for i, e in enumerate(slo["errors"]):
        metrics.append(
            {"Id": f"e{i}", "MetricStat": _metric_stat(a["namespace"], e["metric"], e["stat"], a["dims"], window), "ReturnData": False}
        )
        terms.append(f"FILL(e{i}, 0)")
    metrics.append(
        {
            "Id": "total",
            "MetricStat": _metric_stat(a["namespace"], slo["total"]["metric"], slo["total"]["stat"], a["dims"], window),
            "ReturnData": False,
        }
    )
    return [{"Id": "rate", "Expression": f"100 * ({' + '.join(terms)}) / total", "Label": "error ratio %", "ReturnData": True}, *metrics]


def _dash_dims(dims: dict, cfn: bool) -> list[str]:
    out = []
    for k, d in dims.items():
        out += [k, f"${{{d['param']}}}" if (d.get("param") and cfn) else (d.get("value") or f"<{d.get('param')}>")]
    return out


def cloudwatch_dashboard(design: dict, cfn: bool = False) -> dict:
    region = "${AWS::Region}" if cfn else (design.get("region") or "us-east-1")
    widgets: list[dict] = []
    x = y = 0

    def place(w: dict, width: int = 8, height: int = 6) -> None:
        nonlocal x, y
        if x + width > 24:
            x, y = 0, y + height
        w.update({"x": x, "y": y, "width": width, "height": height})
        widgets.append(w)
        x += width

    def newline() -> None:
        nonlocal x, y
        if x:
            x, y = 0, y + 6

    def text(md: str) -> None:
        nonlocal x, y
        newline()
        widgets.append({"type": "text", "x": 0, "y": y, "width": 24, "height": 1, "properties": {"markdown": md}})
        y += 1

    if design["journeys"]:
        text("## User journeys (SLOs)")
        for j in design["journeys"]:
            slo = j["slo"]
            if slo["mode"] == "average_rate":
                e = slo["errors"][0]
                metrics = [
                    [{"expression": "100*m0", "label": "error ratio %", "id": "rate"}],
                    [j["namespace"], e["metric"], *_dash_dims(j["dims"], cfn), {"stat": e["stat"], "id": "m0", "visible": False}],
                ]
            else:
                metrics = [
                    [
                        {
                            "expression": "100*(" + "+".join(f"FILL(m{i},0)" for i in range(len(slo["errors"]))) + ")/total",
                            "label": "error ratio %",
                            "id": "rate",
                        }
                    ]
                ]
                for i, e in enumerate(slo["errors"]):
                    metrics.append(
                        [j["namespace"], e["metric"], *_dash_dims(j["dims"], cfn), {"stat": e["stat"], "id": f"m{i}", "visible": False}]
                    )
                metrics.append(
                    [
                        j["namespace"],
                        slo["total"]["metric"],
                        *_dash_dims(j["dims"], cfn),
                        {"stat": slo["total"]["stat"], "id": "total", "visible": False},
                    ]
                )
            budget = round(100 - j["availability_pct"], 4)
            place(
                {
                    "type": "metric",
                    "properties": {
                        "title": f"{j['name']}: error ratio (SLO {j['availability_pct']}%)",
                        "region": region,
                        "metrics": metrics,
                        "view": "timeSeries",
                        "period": 300,
                        "annotations": {"horizontal": [{"label": "error budget", "value": budget}]},
                    },
                },
                width=12,
            )
            if j.get("latency_ms"):
                scale = slo.get("latency_scale", 1)
                place(
                    {
                        "type": "metric",
                        "properties": {
                            "title": f"{j['name']}: {j['latency_stat']} latency",
                            "region": region,
                            "metrics": [[j["namespace"], slo["latency_metric"], *_dash_dims(j["dims"], cfn), {"stat": j["latency_stat"]}]],
                            "view": "timeSeries",
                            "period": 60,
                            "annotations": {"horizontal": [{"label": "target", "value": j["latency_ms"] * scale}]},
                        },
                    },
                    width=12,
                )

    for dash in design["dashboards"]:
        # A metric an existing CloudWatch dashboard in the IaC already graphs is not drawn again.
        fresh = [m for m in dash["metrics"] if not m.get("existing")]
        if not fresh:
            continue
        text(f"### {dash.get('title') or dash['kind'].replace('_', ' ')}: {dash['resource']}")
        by_signal: dict[str, list] = {}
        for m in fresh:
            by_signal.setdefault(m["signal"], []).append(m)
        for signal in ("traffic", "errors", "latency", "saturation"):
            ms = by_signal.get(signal)
            if not ms:
                continue
            metrics = []
            for i, m in enumerate(ms):
                if m.get("per_operation"):
                    dim_names = ",".join([*dash["dims"].keys(), "Operation"])
                    flat = _dash_dims(dash["dims"], cfn)
                    filt = " ".join(f'{flat[n]}="{flat[n + 1]}"' for n in range(0, len(flat), 2))
                    metrics.append(
                        [
                            {
                                "expression": f"SEARCH('{{{dash['namespace']},{dim_names}}} MetricName=\"{m['metric']}\" {filt}', '{m['stat']}', 60)",
                                "id": f"s{i}",
                                "label": m["metric"],
                            }
                        ]
                    )
                else:
                    metrics.append([dash["namespace"], m["metric"], *_dash_dims(dash["dims"], cfn), {"stat": m["stat"]}])
            place(
                {
                    "type": "metric",
                    "properties": {
                        "title": f"{dash['resource']}: {signal}",
                        "region": region,
                        "metrics": metrics,
                        "view": "timeSeries",
                        "period": 60,
                    },
                }
            )
    return {"widgets": widgets}


# ---------------------------------------------------------------------------
# Prometheus + YACE
# ---------------------------------------------------------------------------


def _prom_expr(a: dict) -> str:
    sel = prom_selector(a["dims"])
    if a["type"] == "slo_burn":
        slo = a["slo"]
        if slo["mode"] == "average_rate":
            c = slo["count_for_prometheus"]
            errs = [yace_metric(a["namespace"], c["errors"]["metric"], c["errors"]["stat"])]
            total = yace_metric(a["namespace"], c["total"]["metric"], c["total"]["stat"])
        else:
            errs = [yace_metric(a["namespace"], e["metric"], e["stat"]) for e in slo["errors"]]
            total = yace_metric(a["namespace"], slo["total"]["metric"], slo["total"]["stat"])

        def ratio(w: str) -> str:
            num = " + ".join(f"(sum(sum_over_time({m}{sel}[{w}])) or vector(0))" for m in errs)
            return f"100 * ({num}) / sum(sum_over_time({total}{sel}[{w}]))"

        return f"({ratio(_dur(a['long_window_s']))}) > {a['threshold']}\nand\n({ratio(_dur(a['short_window_s']))}) > {a['threshold']}"
    op = CW_OPS[a["comparison"]]
    m = yace_metric(a["namespace"], a["metric"], a["stat"])
    if a["type"] == "ratio":
        den = a["denominator"]
        d = yace_metric(a["namespace"], den["metric"], den["stat"])
        return f"100 * sum({m}{sel}) / sum({d}{sel}) {op} {a['threshold']}"
    if a.get("treat_missing_data") == "breaching" and op in ("<", "<="):
        return f"({m}{sel} {op} {a['threshold']}) or absent({m}{sel})"
    return f"{m}{sel} {op} {a['threshold']}"


def prometheus_rules(design: dict) -> dict:
    rules = []
    for a in design["alerts"]:
        if a["type"] == "slo_burn":
            for_ = "2m" if a["severity"] == "page" else "15m"
        else:
            for_ = _dur(max(60, a["period"] * max(1, a["datapoints_to_alarm"] - 1)))
        rules.append(
            {
                "alert": _cfn_name(a["id"]),
                "expr": _prom_expr(a),
                "for": for_,
                "labels": {
                    "severity": a["severity"],
                    "resource": a["resource"],
                    "signal": a["signal"],
                    "made_using": conventions.MADE_USING_VALUE,
                },
                "annotations": {
                    "summary": a["title"],
                    "description": a["reason"],
                    "action": a["action"],
                    "threshold": a["threshold_why"],
                },
            }
        )
    return {"groups": [{"name": naming(design)["names"]["rules"], "rules": rules}]}


def yace_config(design: dict, region: str | None) -> dict:
    by_ns: dict[str, dict[str, set]] = {}
    periods: dict[str, int] = {}

    def add(ns: str, metric: str, stat: str, period: int = 60) -> None:
        by_ns.setdefault(ns, {}).setdefault(metric, set()).add(stat)
        periods[ns] = min(periods.get(ns, period), period)

    for d in design["dashboards"]:
        for m in d["metrics"]:
            add(d["namespace"], m["metric"], m["stat"])
    for a in design["alerts"]:
        if a["type"] == "slo_burn":
            slo = a["slo"]
            src = slo["count_for_prometheus"] if slo["mode"] == "average_rate" else {"errors": None, "total": slo["total"]}
            errs = [slo["count_for_prometheus"]["errors"]] if slo["mode"] == "average_rate" else slo["errors"]
            for e in errs:
                add(a["namespace"], e["metric"], e["stat"])
            add(a["namespace"], src["total"]["metric"], src["total"]["stat"])
        else:
            add(a["namespace"], a["metric"], a["stat"], a.get("period", 60) if a.get("period", 60) <= 300 else 300)
            if a.get("denominator"):
                add(a["namespace"], a["denominator"]["metric"], a["denominator"]["stat"])
    envs = {e for e in [design.get("env")] if e}
    jobs = []
    for ns, metrics in sorted(by_ns.items()):
        job: dict[str, Any] = {
            "type": ns,
            "regions": [region or "us-east-1"],
            "period": periods[ns],
            "length": max(300, periods[ns]),
            "metrics": [{"name": m, "statistics": sorted(stats)} for m, stats in sorted(metrics.items())],
        }
        if envs:
            job["searchTags"] = [{"key": "Environment", "value": next(iter(envs))}]
        jobs.append(job)
    return {"apiVersion": "v1alpha1", "discovery": {"jobs": jobs}}


def alertmanager_routes(design: dict) -> dict:
    names = naming(design)["names"]
    receivers = {"page": names["page_topic"], "ticket": names["ticket_topic"], "digest": naming(design)["names"]["rules"] + "-digest"}
    label = f'made_using="{conventions.MADE_USING_VALUE}"'
    return {
        "route": {
            "receiver": receivers["ticket"],
            "group_by": ["alertname", "resource"],
            "routes": [
                {"matchers": [label, 'severity="page"'], "receiver": receivers["page"], "repeat_interval": "1h"},
                {"matchers": [label, 'severity="ticket"'], "receiver": receivers["ticket"], "repeat_interval": "12h"},
                {
                    "matchers": [label, 'severity="digest"'],
                    "receiver": receivers["digest"],
                    "group_interval": "24h",
                    "repeat_interval": "24h",
                },
            ],
        },
        "receivers": [{"name": receivers["page"]}, {"name": receivers["ticket"]}, {"name": receivers["digest"]}],
        "_comment": "Merge into your Alertmanager config and fill each receiver (pagerduty_configs, slack_configs, email_configs).",
    }


# ---------------------------------------------------------------------------
# Grafana
# ---------------------------------------------------------------------------


def grafana_dashboard(design: dict) -> dict:
    ds_type = design.get("grafana_datasource", "cloudwatch")
    ds = {"type": ds_type, "uid": "${datasource}"}
    panels: list[dict] = []
    y = 0
    pid = 0

    def next_id() -> int:
        nonlocal pid
        pid += 1
        return pid

    def cw_target(ref: str, ns: str, metric: str, stat: str, dims: dict) -> dict:
        return {
            "refId": ref,
            "datasource": ds,
            "queryMode": "Metrics",
            "metricQueryType": 0,
            "metricEditorMode": 0,
            "region": "default",
            "namespace": ns,
            "metricName": metric,
            "statistic": stat,
            "dimensions": {k: (f"${d['param']}" if d.get("param") else d["value"]) for k, d in dims.items()},
            "matchExact": True,
            "period": "",
            "id": ref.lower(),
        }

    def prom_target(ref: str, expr: str) -> dict:
        return {"refId": ref, "datasource": ds, "expr": expr}

    def row(title: str) -> None:
        nonlocal y
        panels.append({"type": "row", "title": title, "id": next_id(), "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "collapsed": False})
        y += 1

    def ts(title: str, targets: list, x: int, w: int, unit: str = "short", threshold: float | None = None) -> None:
        panel = {
            "type": "timeseries",
            "title": title,
            "id": next_id(),
            "datasource": ds,
            "gridPos": {"h": 8, "w": w, "x": x, "y": y},
            "targets": targets,
            "fieldConfig": {"defaults": {"unit": unit}, "overrides": []},
        }
        if threshold is not None:
            panel["fieldConfig"]["defaults"]["thresholds"] = {
                "mode": "absolute",
                "steps": [{"color": "green", "value": None}, {"color": "red", "value": threshold}],
            }
            panel["fieldConfig"]["defaults"]["custom"] = {"thresholdsStyle": {"mode": "line"}}
        panels.append(panel)

    if design["journeys"]:
        row("User journeys (SLOs)")
        for j in design["journeys"]:
            slo = j["slo"]
            if ds_type == "prometheus":
                sel = prom_selector(j["dims"])
                if slo["mode"] == "average_rate":
                    c = slo["count_for_prometheus"]
                    err = f"sum({yace_metric(j['namespace'], c['errors']['metric'], c['errors']['stat'])}{sel})"
                    tot = f"sum({yace_metric(j['namespace'], c['total']['metric'], c['total']['stat'])}{sel})"
                else:
                    err = " + ".join(
                        f"(sum({yace_metric(j['namespace'], e['metric'], e['stat'])}{sel}) or vector(0))" for e in slo["errors"]
                    )
                    tot = f"sum({yace_metric(j['namespace'], slo['total']['metric'], slo['total']['stat'])}{sel})"
                targets = [prom_target("A", f"100 * ({err}) / {tot}")]
                lat = [prom_target("A", f"{yace_metric(j['namespace'], slo['latency_metric'], 'p99')}{sel}")]
            else:
                if slo["mode"] == "average_rate":
                    e = slo["errors"][0]
                    targets = [
                        cw_target("A", j["namespace"], e["metric"], e["stat"], j["dims"]),
                        {"refId": "R", "datasource": {"type": "__expr__", "uid": "__expr__"}, "type": "math", "expression": "$A * 100"},
                    ]
                else:
                    targets = [
                        cw_target(chr(65 + i), j["namespace"], e["metric"], e["stat"], j["dims"]) for i, e in enumerate(slo["errors"])
                    ]
                    targets.append(cw_target("T", j["namespace"], slo["total"]["metric"], slo["total"]["stat"], j["dims"]))
                    num = " + ".join(f"${chr(65 + i)}" for i in range(len(slo["errors"])))
                    targets.append(
                        {
                            "refId": "R",
                            "datasource": {"type": "__expr__", "uid": "__expr__"},
                            "type": "math",
                            "expression": f"({num}) * 100 / $T",
                        }
                    )
                lat = [cw_target("A", j["namespace"], slo["latency_metric"], j["latency_stat"], j["dims"])]
            ts(
                f"{j['name']}: error ratio % (SLO {j['availability_pct']}%)",
                targets,
                0,
                12,
                "percent",
                round(100 - j["availability_pct"], 4),
            )
            if j.get("latency_ms"):
                unit = "s" if slo.get("latency_scale", 1) != 1 else "ms"
                ts(f"{j['name']}: {j['latency_stat']} latency", lat, 12, 12, unit, j["latency_ms"] * slo.get("latency_scale", 1))
            y += 8

    for dash in design["dashboards"]:
        if not dash["metrics"]:
            continue
        row(f"{dash['resource']} ({dash['kind'].replace('_', ' ')})")
        x = 0
        by_signal: dict[str, list] = {}
        for m in dash["metrics"]:
            by_signal.setdefault(m["signal"], []).append(m)
        for signal in ("traffic", "errors", "latency", "saturation"):
            ms = by_signal.get(signal)
            if not ms:
                continue
            if ds_type == "prometheus":
                sel = prom_selector(dash["dims"])
                targets = [
                    prom_target(chr(65 + i), f"{yace_metric(dash['namespace'], m['metric'], m['stat'])}{sel}") for i, m in enumerate(ms)
                ]
            else:
                targets = []
                for i, m in enumerate(ms):
                    t = cw_target(chr(65 + i), dash["namespace"], m["metric"], m["stat"], dash["dims"])
                    if m.get("per_operation"):
                        t["dimensions"]["Operation"] = "*"
                        t["matchExact"] = False
                    targets.append(t)
            if x + 6 > 24:
                x, y = 0, y + 8
            ts(f"{dash['resource']}: {signal}", targets, x, 6)
            x += 6
        y += 8

    variables = [
        {
            "name": "datasource",
            "type": "datasource",
            "query": ds_type,
            "label": "Data source",
            "current": {},
            "hide": 0,
        }
    ]
    for name, p in sorted(design["params"].items()):
        variables.append(
            {"name": name, "type": "textbox", "label": f"{p['resource']} {p['dimension']}", "query": p.get("default") or "", "hide": 0}
        )
    return {
        "title": naming(design)["names"]["dashboard"],
        "uid": re.sub(r"[^a-zA-Z0-9_-]+", "-", naming(design)["names"]["dashboard"])[:40],
        "tags": [f"{conventions.MADE_USING_KEY}:{conventions.MADE_USING_VALUE}", design["stack"]],
        "timezone": "browser",
        "schemaVersion": 39,
        "version": 1,
        "editable": True,
        "time": {"from": "now-6h", "to": "now"},
        "templating": {"list": variables},
        "annotations": {"list": []},
        "panels": panels,
    }


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def _fmt_threshold(a: dict) -> str:
    v = a["threshold"]
    return f"{int(v)}" if float(v).is_integer() else f"{v:g}"


def report(design: dict, mmap: dict) -> str:
    a_by_sev: dict[str, list] = {}
    for a in design["alerts"]:
        a_by_sev.setdefault(a["severity"], []).append(a)
    L: list[str] = []
    w = L.append
    w(f"# Observability design: {design['stack']}\n")
    w(
        f"Generated by gaugeloom from IaC and interview answers. Criticality **{design['criticality']}**, on-call **{design['oncall']}**, "
        f"alert budget **{design['alert_budget']}**. Nothing was deployed; review, fill the parameters, then deploy it yourself.\n"
    )
    counts = ", ".join(f"{len(v)} {k}" for k, v in sorted(a_by_sev.items(), key=lambda kv: ["page", "ticket", "digest"].index(kv[0])))
    w("## Summary\n")
    w(
        f"- Alerts: {len(design['alerts'])} ({counts or 'none'}); {len(design['dropped_for_budget'])} more considered and left on the dashboard by the budget."
    )
    w(f"- Journeys with SLO alerts: {len(design['journeys'])}.")
    w(f"- Resources on the dashboard: {len(design['dashboards'])}.")
    w(f"- Tier 2 custom metrics suggested: {len(design['tier2'])} (none alert until you accept them).")
    if design.get("waiting"):
        w(f"- Alarms waiting on an answer before they get a threshold: {len(design['waiting'])} (see Waiting on you).")
    w("")

    ex = design.get("existing") or {}
    w("## Existing observability\n")
    if ex.get("summary"):
        w("Found in the IaC: " + "; ".join(ex["summary"]) + ". The design builds on it: alarms that already exist are not duplicated.\n")
    else:
        w("Nothing found in the IaC (no alarms, dashboards, agents or tracing).\n")
    outside = ex.get("outside_iac") or []
    if outside:
        w(
            f"Outside the IaC you run: {', '.join(outside)}. "
            + (
                "Alerts you already have there are skipped (listed under Considered, not alerted)."
                if ex.get("external_mode") == "complement"
                else "You chose to replace them; retire the old alerts listed below once these are live."
            )
            + "\n"
        )
    writable = {
        "cloudwatch",
        "cloudwatch alarms",
        "prometheus",
        "grafana",
        "amazon managed grafana",
        "amazon managed service for prometheus",
    }
    other = [t for t in list(outside) + list(ex.get("tools") or []) if str(t).lower() not in writable]
    if other:
        w(
            f"gaugeloom does not write {', '.join(sorted(set(map(str, other))))} configuration yet. Every alert below states its metric, statistic, "
            "threshold and window, so it can be recreated there by hand.\n"
        )
    retire = [a for a in design["alerts"] if a.get("retire_external")]
    if retire:
        w("Retire after go-live: " + "; ".join(f"{a['retire_external']} (replaced by {a['title']})" for a in retire) + ".\n")
    for dash in design.get("existing_dashboards") or []:
        graphs = [x for x in dash.get("widgets") or [] if x.get("type") == "metric"]
        if not graphs:
            continue
        reused = sorted({f"{d['resource']} {m['metric']}" for d in design["dashboards"] for m in d["metrics"] if m.get("existing")})
        w(
            f"Dashboard `{dash.get('name') or dash.get('id')}` already has {len(graphs)} graphs. "
            + (
                f"{len(reused)} of the metrics below are on it, so the generated dashboard leaves them out and only alarms are added for them.\n"
                if reused
                else "None of the metrics below are on it yet.\n"
            )
        )
    imps = design.get("improvements") or []
    if imps:
        rec = sum(1 for i in imps if i["priority"] == "recommended")
        w(f"Improvements found: {len(imps)} ({rec} recommended, {len(imps) - rec} optional).")
        for i in imps:
            w(f"- {i['title']} ({i['priority']}): {i['why']}")
        where = "`iac-patch/changes.md`" if design.get("integration") == "existing_iac" else "the list above"
        w(f"\nEach comes with the exact change in your IaC format in {where}; nothing is applied until you approve it.\n")

    cov = design.get("coverage") or {}
    if cov:
        read = cov.get("read") or {}
        w("## Coverage\n")
        w(
            f"Read {read.get('total', 0)} resources from the IaC: {len(cov.get('monitored') or [])} watched by this design, "
            f"{len(cov.get('left_out') or [])} read but not watched (reasons below), {len(cov.get('unsupported') or [])} of a type gaugeloom "
            f"does not know yet, {read.get('wiring', 0)} that only wire others together (routes, subscriptions, add-ons), "
            f"{read.get('no_metrics', 0)} with no metrics of their own (IAM, networking, policies) and {read.get('observability', 0)} "
            "observability resources (dashboards, alarms, log settings).\n"
        )
        for item in cov.get("left_out") or []:
            w(f"- {item['title']} `{item['resource']}`: {item['why']}")
        for u in cov.get("unsupported") or []:
            w(f"- `{u['id']}` ({u['type']}): not in the metric map yet.")
        w("")
        now: dict[str, list[str]] = {"alarmed": [], "silent": [], "none": []}
        for item in cov.get("monitored") or []:
            now[item["today"]].append(f"{item['title']} `{item['resource']}`")
        w("Today, before this design, of the resources it watches:\n")
        for state, words in (
            ("none", "no alarm in this IaC"),
            ("silent", "only silent alarms"),
            ("alarmed", "an alarm that takes an action"),
        ):
            w(f"- {len(now[state])} with {words}" + (f": {', '.join(now[state])}" if now[state] else ""))
        if cov.get("unmatched_alarms"):
            w(
                f"- {len(cov['unmatched_alarms'])} alarm(s) could not be tied to a resource: "
                + ", ".join(
                    f"`{a['name']}` ({' '.join(str(x) for x in (a['namespace'], a['metric']) if x) or 'metric math'})"
                    for a in cov["unmatched_alarms"]
                )
                + ". If one watches a resource listed above as having no alarm, that gap is smaller than it looks."
            )
        w("")

    sl = design.get("service_levels") or {}
    if sl.get("journeys") or sl.get("sla"):
        days = sl.get("window_days", 30)
        w("## Service levels: SLI, SLO and SLA\n")
        w(
            "The SLI is what is measured, the SLO is your internal target on it, and the SLA is what you promise customers. "
            "Every SLO should be stricter than the SLA, so the alerts fire while there is still budget left.\n"
        )
        sla = sl.get("sla") or {}
        if sla.get("exists"):
            pct = f"{sla['availability_pct']}% availability" if sla.get("availability_pct") is not None else "availability not given"
            parts = [f"SLA: {pct}"]
            if sla.get("window"):
                parts.append(f"per {str(sla['window']).replace('_', ' ')}")
            parts.append(f"measured by {sla.get('measured_by') or 'a method not stated'}")
            parts.append(f"penalty {sla.get('penalty') or 'not stated'}")
            w(", ".join(parts) + ".\n")
        else:
            w("SLA: none (your answer, or not asked). The SLOs below are internal targets.\n")
        w(f"| Journey | SLI | SLO | Error budget ({days} days) |")
        w("|---|---|---|---|")
        for item in sl.get("journeys") or []:
            slo = item["slo"]
            lat = slo.get("latency") or {}
            target = []
            if slo.get("availability_pct") is not None:
                target.append(f"{slo['availability_pct']}% available")
            if lat.get("threshold_ms"):
                target.append(f"{lat.get('pct') or '?'}% of requests under {lat['threshold_ms']} ms")
            sli = "; ".join(v for v in (item["sli"].get("availability"), item["sli"].get("latency")) if v)
            budget = (
                f"{slo['error_budget_minutes']} minutes of full outage"
                if slo.get("error_budget_minutes") is not None
                else "no availability SLO yet"
            )
            w(f"| {item['journey']} | {sli or '-'} | {', '.join(target) or 'not set (waiting on you)'} | {budget} |")
        w(
            f"\nBurn-rate alerts follow the multiwindow, multi-burn-rate method, scaled to the {days}-day window: the fast alert fires when 2% of "
            "the budget goes in 1 hour (confirmed over 5 minutes), the slow one when 5% goes in 6 hours (confirmed over 30 minutes)."
            + (f" Error budget policy: {str(sl['error_budget_policy']).replace('_', ' ')}." if sl.get("error_budget_policy") else "")
            + "\n"
        )
        for warn in sl.get("warnings") or []:
            w(f"> **Check:** {warn}\n")

    waiting = design.get("waiting") or []
    if waiting:
        w("## Waiting on you\n")
        w(
            "These alarms are designed but have no threshold yet, because the number they need was not in the IaC, your documents or your "
            "answers. gaugeloom does not guess it. Their graphs are on the dashboard already. Answer the question named and re-run the design.\n"
        )
        w("| Alarm | Needs | Question |")
        w("|---|---|---|")
        for x in waiting:
            w(f"| {x['title']} | {x['why'].removeprefix('needs ')} | `{x['needs']}` |")
        w("")

    w("## Alerts\n")
    w("Every alert names why it exists and what the responder does first.\n")
    for sev in ("page", "ticket", "digest"):
        items = a_by_sev.get(sev) or []
        if not items:
            continue
        w(f"### {sev.capitalize()} ({len(items)})\n")
        w("| Alert | Signal | Threshold | Why it exists | First action | Source |")
        w("|---|---|---|---|---|---|")
        for a in items:
            mark = (
                f" *({SOURCE_LABEL.get(a.get('threshold_source'), a.get('threshold_source') or '')})*" if a.get("threshold_source") else ""
            )
            src = f"[{'AWS recommended' if a['aws_recommended'] else 'doc'}]({a['source']})" if a.get("source") else ""
            what = a.get("metric") or "SLO burn rate"
            w(
                f"| **{a['title']}** | {a['signal']} ({what}) | {_fmt_threshold(a)}: {a['threshold_why']}{mark} | {a['reason']} | {a['action']} | {src} |"
            )
        w("")

    if design["dropped_for_budget"] or design["skipped"]:
        w("## Considered, not alerted\n")
        for d in design["dropped_for_budget"]:
            w(f"- {d['title']} ({d['severity']}): {d['why']}.")
        for s in design["skipped"]:
            w(f"- {s['resource']} `{s['alarm']}`: {s['why']}.")
        w("")

    if design["tier2"]:
        w("## Tier 2: suggested custom metrics\n")
        w("Not created and not alerting. Accept one by instrumenting it, then add its alert.\n")
        w("| Metric | For | How to emit | Cost | Why | Suggested alert |")
        w("|---|---|---|---|---|---|")
        for t in design["tier2"]:
            w(f"| {t['name']} | {t['resource']} | {t['emit']} | {t.get('cost', '?')} | {t['reason']} | {t.get('suggested_alert', '-')} |")
        w("")

    ans = design.get("answers") or {}
    li = ans.get("last_incident") or {}
    extra = []
    if isinstance(li, dict) and li.get("incident"):
        extra.append(
            f"- Last incident: {li['incident']}. Check that an alert above would have caught it; if none would, add a Tier 2 metric for it."
        )
    if isinstance(li, dict) and li.get("noisiest_alert"):
        extra.append(f"- Noisiest alert today: {li['noisiest_alert']}. Do not carry it over unless it appears above with a reason.")
    if ans.get("peak_hours"):
        extra.append(f"- Revenue-critical hours: {ans['peak_hours']}. Office-hours paging must cover them.")
    comp = ans.get("compliance") or {}
    if isinstance(comp, dict) and comp.get("regimes"):
        extra.append(
            f"- Compliance: {', '.join(comp['regimes'])}; retention {comp.get('retention_days') or 'unspecified'} days. The SLO panels double as availability evidence."
        )
    dc = ans.get("deploy_cadence") or {}
    if isinstance(dc, dict) and dc.get("markers"):
        extra.append(
            f"- Deploys {dc.get('cadence', '')}: add deploy annotations (Grafana annotations API or a CloudWatch dashboard text widget per release) so incidents line up with changes."
        )
    if extra:
        w("## From your answers\n")
        L.extend(extra)
        w("")

    if design["risks"]:
        w("## Risks found in the IaC\n")
        for r in design["risks"]:
            w(f"- {r}")
        w("")

    w("## Assumed from IaC (not asked)\n")
    for n in design["inferred_from_iac"]:
        w(f"- {n}")
    w("")
    if design["assumptions"]:
        w("## Choices assumed (questions not answered; none of them sets a threshold)\n")
        for n in design["assumptions"]:
            w(f"- {n}")
        w("")
    if design["notes"]:
        w("## Notes\n")
        for n in design["notes"]:
            w(f"- {n}")
        w("")

    if design["params"]:
        w("## Parameters to fill before deploying\n")
        w(
            "IaC cannot know these values (they contain generated IDs). The CloudFormation template takes them as parameters; Grafana has a text variable for each.\n"
        )
        w("| Parameter | What to put there | Prometheus match |")
        w("|---|---|---|")
        for name, p in sorted(design["params"].items()):
            w(f"| `{name}` | {p['description']} | `{p.get('prom_regex') or 'fill ${' + name + '} in rules.yaml'}` |")
        w("")

    kinds = sorted({d["kind"] for d in design["dashboards"]})
    vnotes = []
    for k in kinds:
        spec = mmap["kinds"].get(k, {})
        if spec.get("verified_note"):
            vnotes.append(f"- **{k}**: {spec['verified_note']}")
        for al in spec.get("alarms") or []:
            if al.get("verified_note") and any(
                a.get("kind") == k and a["id"].endswith(al["id"].replace("_", "-")) for a in design["alerts"]
            ):
                vnotes.append(f"- **{k} {al['id']}**: {al['verified_note']}")
    if vnotes:
        w("## Verification notes\n")
        w("Metric names, dimensions and statistics were checked against AWS documentation. Where it matters:\n")
        L.extend(vnotes)
        w("")
        w(f"- **Prometheus**: {mmap['yace']['caveat']} (YACE {mmap['yace']['version']}).")
        w("")

    w("## Deploying (you run these; gaugeloom never does)\n")
    outs = design["outputs"]
    if "cloudwatch" in outs:
        w(
            "```bash\n# CloudWatch alarms, SNS topics and dashboard as one stack\naws cloudformation deploy --template-file cloudwatch/alarms.yaml \\\n  --stack-name "
            + naming(design)["names"]["rules"]
            + " \\\n  --parameter-overrides AlertEmail=you@example.com"
            + "".join(f" {p}=..." for p in sorted(design["params"]))
            + "\n```\n"
        )
    if "prometheus" in outs:
        w(
            "```bash\npromtool check rules prometheus/rules.yaml\n# Run YACE with prometheus/yace.yaml, load rules.yaml into Prometheus, merge alertmanager.yaml\n```\n"
        )
    if "grafana" in outs:
        w(
            "Import `grafana/dashboard.json` in Grafana (Dashboards, New, Import) and pick your "
            + design.get("grafana_datasource", "cloudwatch")
            + " data source.\n"
        )
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# Write everything
# ---------------------------------------------------------------------------


def write_all(
    design: dict, out: Path, mmap: dict, inventory: dict | None = None, answers: dict | None = None, preview_only: bool = False
) -> list[str]:
    """preview_only writes the review files only (preview, catalog, report, design.json); the code
    outputs follow once the user approves. design.json records a hash of each code file so a re-run
    never overwrites a file the user edited (see run.py)."""
    from . import iac_patch, preview  # noqa: PLC0415 (both render through this module)

    out.mkdir(parents=True, exist_ok=True)
    written = []
    hashes: dict[str, str] = {}

    def put(rel: str, text: str, track: bool = True) -> None:
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        written.append(rel)
        if track:
            hashes[rel] = hashlib.sha256(text.encode()).hexdigest()

    design["stage"] = "preview" if preview_only else "code"
    outs = design["outputs"]
    if not preview_only:
        if "cloudwatch" in outs:
            put("cloudwatch/alarms.yaml", dump_yaml(cloudwatch_alarms(design)))
            put("cloudwatch/dashboard.json", json.dumps(cloudwatch_dashboard(design), indent=2) + "\n")
        if "prometheus" in outs:
            put("prometheus/rules.yaml", dump_yaml(prometheus_rules(design)))
            exporter = (design.get("answers", {}).get("existing_prometheus") or {}).get("exporter", "none")
            if exporter in ("none", None, "yace"):
                put("prometheus/yace.yaml", dump_yaml(yace_config(design, design.get("region"))))
            put("prometheus/alertmanager.yaml", dump_yaml(alertmanager_routes(design)))
        if "grafana" in outs:
            put("grafana/dashboard.json", json.dumps(grafana_dashboard(design), indent=2) + "\n")
    put("observability-design.md", report(design, mmap), track=False)
    put("metrics-and-alerts.md", preview.catalog_md(design, mmap), track=False)
    put("preview/dashboard.html", preview.preview_html(design, mmap), track=False)
    if not preview_only and design.get("integration") == "existing_iac":
        for rel, text in iac_patch.write(design, inventory).items():
            put(rel, text)
    design["file_hashes"] = hashes
    put("design.json", json.dumps(design, indent=1, default=str) + "\n", track=False)
    if inventory is not None:
        put("inventory.json", json.dumps(inventory, indent=1, default=str) + "\n", track=False)
    if answers is not None:
        put("answers-used.yaml", dump_yaml(answers), track=False)
    return written
