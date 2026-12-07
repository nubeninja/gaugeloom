"""Find observability that the IaC already defines.

The readers call these helpers for every resource. What they find goes into
``inventory["observability"]`` (dashboards, log groups, signals) and
``inventory["existing_alarms"]``. The designer builds on it: existing alarms are not
duplicated, and gaps or weak spots become improvements the user approves.

Only names and field labels are recorded, never environment variable values, so a
secret in an environment block never reaches the inventory.
"""

from __future__ import annotations

import json
import re
from typing import Any

# Third-party tools, matched in Lambda layer ARNs, environment variable names, container
# images and function names. The tool name is what the report shows.
TOOL_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("Datadog", re.compile(r"datadog|:464622532012:layer:|^DD_(API_KEY|SITE|TRACE_ENABLED|SERVICE)$", re.I)),
    ("New Relic", re.compile(r"newrelic|new-relic|^NEW_RELIC_|:451483290750:layer:", re.I)),
    ("Dynatrace", re.compile(r"dynatrace|^DT_(TENANT|CONNECTION_POINT)", re.I)),
    ("OpenTelemetry", re.compile(r"aws-otel|otel-collector|opentelemetry|^OTEL_EXPORTER_OTLP", re.I)),
    ("CloudWatch Lambda Insights", re.compile(r"LambdaInsightsExtension", re.I)),
    ("Grafana Agent", re.compile(r"grafana/agent|grafana/alloy", re.I)),
    ("Prometheus", re.compile(r"prom/prometheus", re.I)),
    ("Sentry", re.compile(r"sentry|^SENTRY_DSN$", re.I)),
    ("Honeycomb", re.compile(r"honeycomb", re.I)),
    ("Elastic APM", re.compile(r"elastic-apm|^ELASTIC_APM_", re.I)),
    ("Lumigo", re.compile(r"lumigo", re.I)),
    ("Splunk", re.compile(r"splunk|signalfx", re.I)),
]

# Terraform resource prefixes of observability providers.
TF_TOOL_PREFIXES = {
    "datadog_": "Datadog",
    "newrelic_": "New Relic",
    "grafana_": "Grafana",
    "pagerduty_": "PagerDuty",
    "opsgenie_": "Opsgenie",
    "dynatrace_": "Dynatrace",
    "sumologic_": "Sumo Logic",
    "honeycombio_": "Honeycomb",
    "signalfx_": "Splunk Observability",
    "elasticstack_": "Elastic",
}

# CloudFormation registry types of observability vendors.
CFN_TOOL_PREFIXES = {"Datadog::": "Datadog", "NewRelic::": "New Relic", "PagerDuty::": "PagerDuty", "Dynatrace::": "Dynatrace"}

# Native AWS observability resources: (CloudFormation type, Terraform type, signal, label).
NATIVE = [
    ("AWS::CloudWatch::Dashboard", "aws_cloudwatch_dashboard", "dashboard", "CloudWatch dashboard"),
    ("AWS::CloudWatch::CompositeAlarm", "aws_cloudwatch_composite_alarm", "composite_alarm", "CloudWatch composite alarm"),
    ("AWS::CloudWatch::AnomalyDetector", None, "anomaly_detector", "CloudWatch anomaly detector"),
    (
        "AWS::CloudWatch::MetricStream",
        "aws_cloudwatch_metric_stream",
        "metric_stream",
        "CloudWatch metric stream (metrics leave AWS for another tool)",
    ),
    ("AWS::Logs::MetricFilter", "aws_cloudwatch_log_metric_filter", "metric_filter", "log metric filter"),
    (
        "AWS::Logs::SubscriptionFilter",
        "aws_cloudwatch_log_subscription_filter",
        "log_subscription",
        "log subscription (logs forwarded elsewhere)",
    ),
    ("AWS::Synthetics::Canary", "aws_synthetics_canary", "canary", "CloudWatch Synthetics canary"),
    ("AWS::XRay::Group", "aws_xray_group", "xray", "X-Ray group"),
    ("AWS::XRay::SamplingRule", "aws_xray_sampling_rule", "xray", "X-Ray sampling rule"),
    (
        "AWS::ApplicationInsights::Application",
        "aws_applicationinsights_application",
        "application_insights",
        "CloudWatch Application Insights",
    ),
    ("AWS::RUM::AppMonitor", "aws_rum_app_monitor", "rum", "CloudWatch RUM app monitor"),
    ("AWS::InternetMonitor::Monitor", "aws_internetmonitor_monitor", "internet_monitor", "CloudWatch Internet Monitor"),
    ("AWS::Oam::Link", "aws_oam_link", "cross_account", "cross-account observability link"),
    ("AWS::Oam::Sink", "aws_oam_sink", "cross_account", "cross-account observability sink"),
    ("AWS::APS::Workspace", "aws_prometheus_workspace", "prometheus", "Amazon Managed Service for Prometheus"),
    ("AWS::Grafana::Workspace", "aws_grafana_workspace", "grafana", "Amazon Managed Grafana"),
]
CFN_NATIVE = {c: (s, label) for c, _t, s, label in NATIVE if c}
TF_NATIVE = {t: (s, label) for _c, t, s, label in NATIVE if t}
# Types that are observability only: read here, never reported as unsupported.
CFN_OBS_TYPES = set(CFN_NATIVE) - {"AWS::APS::Workspace", "AWS::Grafana::Workspace"}
TF_OBS_TYPES = set(TF_NATIVE) - {"aws_prometheus_workspace", "aws_grafana_workspace"}

# Signals that do not by themselves mean someone watches the stack.
PASSIVE = {"log_group", "access_logs", "log_subscription"}


def empty() -> dict:
    return {"dashboards": [], "log_groups": [], "signals": []}


def signal(inv: dict, kind: str, label: str, where: str, evidence: str, tool: str | None = None) -> None:
    item = {"type": kind, "label": label, "where": where, "evidence": evidence}
    if tool:
        item["tool"] = tool
    if item not in inv["observability"]["signals"]:
        inv["observability"]["signals"].append(item)


def tools_in(texts: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """(tool, evidence) for every (evidence, text) pair that names a known tool."""
    found = []
    for evidence, text in texts:
        if not isinstance(text, str):
            continue
        for tool, pat in TOOL_PATTERNS:
            if pat.search(text) and (tool, evidence) not in found:
                found.append((tool, evidence))
    return found


def _layer_texts(layers: Any) -> list[tuple[str, str]]:
    out = []
    for layer in layers or []:
        if isinstance(layer, str):
            out.append(("Lambda layer", layer))
    return out


def _env_texts(env: Any) -> list[tuple[str, str]]:
    # Names only: values can hold secrets and are never read.
    return [(f"environment variable {k}", str(k)) for k in (env or {}) if isinstance(k, str)]


def lambda_tools(inv: dict, where: str, name: Any, layers: Any, env: Any) -> None:
    texts = _layer_texts(layers) + _env_texts(env)
    if isinstance(name, str):
        texts.append(("function name", name))
    for tool, evidence in tools_in(texts):
        signal(inv, "tool", tool, where, evidence, tool=tool)


def container_tools(inv: dict, where: str, containers: list[dict]) -> None:
    texts: list[tuple[str, str]] = []
    for c in containers:
        image = c.get("Image") or c.get("image")
        if isinstance(image, str):
            texts.append((f"container image {image.split('@')[0]}", image))
        for e in c.get("Environment") or c.get("environment") or []:
            n = e.get("Name") or e.get("name")
            if isinstance(n, str):
                texts.append((f"container environment variable {n}", n))
    for tool, evidence in tools_in(texts):
        signal(inv, "tool", tool, where, evidence, tool=tool)


def tf_containers(value: Any) -> list[dict]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return []
    return [c for c in value if isinstance(c, dict)] if isinstance(value, list) else []


_SEARCH = re.compile(r"SEARCH\(\s*'\{([^,}]+)[^}]*\}([^']*)'")
_METRIC_NAME = re.compile(r'MetricName\s*=\s*"([^"]+)"')


def dashboard_widgets(body: Any) -> list[dict]:
    """The metric widgets of an existing dashboard body: title, region and the metrics they graph.

    Reads the JSON a CloudWatch dashboard stores (a string in a plan or state, or a template value).
    Handles the "." and "..." shorthand of the metrics array and SEARCH() expressions. A body that
    is not known yet (computed at apply) gives an empty list.
    """
    if isinstance(body, str) and body.startswith("<unresolved:sub:") and body.endswith(">"):
        body = body[len("<unresolved:sub:") : -1]  # Fn::Sub with a pseudo parameter left in; the JSON still parses
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except json.JSONDecodeError:
            return []
    if not isinstance(body, dict):
        return []
    out = []
    for w in body.get("widgets") or []:
        if not isinstance(w, dict):
            continue
        p = w.get("properties") or {}
        if w.get("type") == "text":
            first = next((ln.strip("# ").strip() for ln in str(p.get("markdown", "")).splitlines() if ln.strip()), "")
            if first:
                out.append({"type": "text", "title": first[:160]})
            continue
        if w.get("type") != "metric":
            continue
        series, prev = [], []
        for row in p.get("metrics") or []:
            if not isinstance(row, list):
                continue
            opts = row[-1] if row and isinstance(row[-1], dict) else {}
            vals = [x for x in row if not isinstance(x, dict)]
            if not vals:
                for ns, metric in _search_metrics(str(opts.get("expression", ""))):
                    series.append(
                        {
                            "namespace": ns,
                            "metric": metric,
                            "dims": {},
                            "label": opts.get("label"),
                            "search": True,
                            "search_text": str(opts.get("expression", ""))[:300],
                        }
                    )
                continue
            if vals[0] == "...":
                rest = vals[1:]
                vals = prev[: max(0, len(prev) - len(rest))] + rest
            vals = [prev[i] if v == "." and i < len(prev) else v for i, v in enumerate(vals)]
            prev = vals
            if len(vals) < 2:
                continue
            dims = {str(k): str(v) for k, v in zip(vals[2::2], vals[3::2], strict=False)}
            series.append(
                {
                    "namespace": str(vals[0]),
                    "metric": str(vals[1]),
                    "dims": dims,
                    "label": opts.get("label"),
                    "region": opts.get("region"),
                    "stat": opts.get("stat") or p.get("stat"),
                }
            )
        out.append(
            {
                "type": "metric",
                "title": p.get("title") or "",
                "region": p.get("region"),
                "view": p.get("view") or "timeSeries",
                "stat": p.get("stat"),
                "width": w.get("width"),
                "series": series,
            }
        )
    return out


def _search_metrics(expr: str) -> list[tuple[str, str]]:
    found = []
    for m in _SEARCH.finditer(expr):
        for name in _METRIC_NAME.findall(m.group(2)):
            found.append((m.group(1).strip(), name))
    return found


def has_existing(inv: dict) -> bool:
    """True when the IaC shows that someone already watches this stack."""
    obs = inv.get("observability") or empty()
    if inv.get("existing_alarms") or obs["dashboards"]:
        return True
    return any(s["type"] not in PASSIVE for s in obs["signals"])


def summary(inv: dict) -> list[str]:
    """Short phrases naming what was found, for questions and the report."""
    obs = inv.get("observability") or empty()
    out = []
    alarms = inv.get("existing_alarms") or []
    if alarms:
        quiet = sum(1 for a in alarms if not a.get("has_actions"))
        out.append(f"{len(alarms)} CloudWatch alarm{'s' if len(alarms) != 1 else ''}" + (f" ({quiet} notify nobody)" if quiet else ""))
    if obs["dashboards"]:
        out.append(f"{len(obs['dashboards'])} CloudWatch dashboard{'s' if len(obs['dashboards']) != 1 else ''}")
    by_label: dict[str, int] = {}
    for s in obs["signals"]:
        if s["type"] in ("dashboard", "log_group"):
            continue
        by_label[s["label"]] = by_label.get(s["label"], 0) + 1
    for label, n in sorted(by_label.items()):
        out.append(label + (f" ({n} places)" if n > 1 else ""))
    if obs["log_groups"]:
        forever = sum(1 for lg in obs["log_groups"] if not lg.get("retention_days"))
        out.append(
            f"{len(obs['log_groups'])} log group{'s' if len(obs['log_groups']) != 1 else ''}"
            + (f" ({forever} keep logs forever)" if forever else "")
        )
    return out


def tools(inv: dict) -> list[str]:
    obs = inv.get("observability") or empty()
    return sorted({s["tool"] for s in obs["signals"] if s.get("tool")})


def comparable(inv: dict) -> dict:
    """Format-independent view of what was found, for the parity test."""
    obs = inv.get("observability") or empty()
    ids = {r["id"]: r["label"] for r in inv["resources"]}
    return {
        "alarms": sorted(
            (
                a.get("namespace"),
                a.get("metric"),
                tuple(ids.get(t, t) for t in a.get("targets") or []),
                a.get("threshold"),
                bool(a.get("has_actions")),
            )
            for a in inv.get("existing_alarms") or []
        ),
        "dashboards": sorted(d.get("name") or "" for d in obs["dashboards"]),
        "log_groups": sorted((lg.get("name") or "", lg.get("retention_days")) for lg in obs["log_groups"]),
        # Where a signal sits is compared only for inventory resources; other ids differ by format.
        "signals": sorted({(s["type"], s["label"], ids.get(s["where"], "")) for s in obs["signals"]}),
    }
