"""Offline checks on a design and its generated files. No AWS access, no network."""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

import yaml

from .generate import CW_OPS, STANDARD_STATS

STAT_RE = re.compile(r"^(p\d{1,2}(\.\d{1,2})?|tm\d{1,2}|wm\d{1,2}|tc\d{1,2}|ts\d{1,2})$")
TREAT = {"breaching", "notBreaching", "ignore", "missing"}


def mapped_metrics(mmap: dict) -> set[tuple[str, str]]:
    out = set()
    for spec in mmap["kinds"].values():
        ns = spec["namespace"]
        for m in spec.get("dashboard") or []:
            out.add((ns, m["metric"]))
        for a in spec.get("alarms") or []:
            out.add((a.get("namespace", ns), a["metric"]))
            if a.get("denominator"):
                out.add((ns, a["denominator"]["metric"]))
        slo = spec.get("slo") or {}
        for e in slo.get("errors") or []:
            out.add((ns, e["metric"]))
        if slo.get("total"):
            out.add((ns, slo["total"]["metric"]))
        if slo.get("latency_metric"):
            out.add((ns, slo["latency_metric"]))
        for e in (slo.get("count_for_prometheus") or {}).values():
            out.add((ns, e["metric"]))
    return out


def check_design(design: dict, mmap: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    known = mapped_metrics(mmap)
    notifying = [a for a in design["alerts"] if a["severity"] in ("page", "ticket")]
    if len(notifying) > design["alert_budget"]:
        errors.append(f"alert budget exceeded: {len(notifying)} > {design['alert_budget']}")
    ids = [a["id"] for a in design["alerts"]]
    if len(ids) != len(set(ids)):
        errors.append("duplicate alert ids")
    for a in design["alerts"]:
        where = a["id"]
        for field in ("reason", "action", "threshold_why", "title"):
            if not str(a.get(field) or "").strip():
                errors.append(f"{where}: missing {field}")
        if a["severity"] not in ("page", "ticket", "digest"):
            errors.append(f"{where}: bad severity {a['severity']}")
        if a["type"] in ("metric", "ratio"):
            if (a["namespace"], a["metric"]) not in known:
                errors.append(f"{where}: {a['namespace']} {a['metric']} is not in the reviewed metric map")
            if a["stat"] not in STANDARD_STATS and not STAT_RE.match(a["stat"]):
                errors.append(f"{where}: invalid statistic {a['stat']}")
            if a["comparison"] not in CW_OPS:
                errors.append(f"{where}: invalid comparison {a['comparison']}")
            p = a["period"]
            if p not in (10, 20, 30) and p % 60:
                errors.append(f"{where}: period {p} must be 10, 20, 30 or a multiple of 60")
            if p * a["evaluation_periods"] > 86400:
                errors.append(f"{where}: period x evaluation periods exceeds one day")
            if not 1 <= a["datapoints_to_alarm"] <= a["evaluation_periods"]:
                errors.append(f"{where}: datapoints_to_alarm must be between 1 and evaluation_periods")
            if a.get("treat_missing_data", "notBreaching") not in TREAT:
                errors.append(f"{where}: invalid treat_missing_data")
        if a["type"] in ("metric", "ratio", "slo_burn") and not a.get("threshold_source") and not a.get("user_set"):
            errors.append(f"{where}: threshold has no recorded source")
    for x in design.get("waiting") or []:
        warnings.append(f"{x['title']}: no alarm yet, it {x['why']} (question {x['needs']})")
    for d in design["dashboards"]:
        for m in d["metrics"]:
            if (d["namespace"], m["metric"]) not in known:
                errors.append(f"dashboard {d['resource']}: {m['metric']} not in metric map")
    for name, p in design["params"].items():
        warnings.append(f"parameter {name} must be filled before deploying: {p['description']}")
    return errors, warnings


def _refs(node, found: set) -> None:
    if isinstance(node, dict):
        if set(node) == {"Ref"}:
            found.add(node["Ref"])
        for v in node.values():
            _refs(v, found)
    elif isinstance(node, list):
        for v in node:
            _refs(v, found)


def check_files(out: Path, design: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    cw = out / "cloudwatch" / "alarms.yaml"
    if cw.exists():
        tpl = yaml.safe_load(cw.read_text())
        refs: set[str] = set()
        _refs(tpl["Resources"], refs)
        known = set(tpl.get("Parameters", {})) | set(tpl["Resources"]) | {"AWS::Region", "AWS::StackName", "AWS::AccountId"}
        for r in sorted(refs - known):
            errors.append(f"cloudwatch/alarms.yaml: Ref to unknown {r}")
        for sub in re.findall(r"\$\{([^}!]+)\}", json.dumps(tpl["Resources"])):
            if sub not in known:
                errors.append(f"cloudwatch/alarms.yaml: Fn::Sub variable {sub} is undefined")
        names = [
            r["Properties"].get("AlarmName")
            for r in tpl["Resources"].values()
            if r["Type"].startswith("AWS::CloudWatch::") and "Alarm" in r["Type"]
        ]
        if len(names) != len(set(names)):
            errors.append("cloudwatch/alarms.yaml: duplicate alarm names")
        for lid, r in tpl["Resources"].items():
            if r["Type"] == "AWS::CloudWatch::Alarm":
                pr = r["Properties"]
                if "Metrics" not in pr and not (pr.get("Statistic") or pr.get("ExtendedStatistic")):
                    errors.append(f"cloudwatch/alarms.yaml: {lid} has no statistic")
                if len(pr.get("AlarmDescription", "")) > 1024:
                    errors.append(f"cloudwatch/alarms.yaml: {lid} description over 1024 characters")
        body = tpl["Resources"]["Dashboard"]["Properties"]["DashboardBody"]["Fn::Sub"]
        json.loads(body)
    for rel in ("cloudwatch/dashboard.json", "grafana/dashboard.json"):
        p = out / rel
        if p.exists():
            try:
                doc = json.loads(p.read_text())
            except json.JSONDecodeError as exc:
                errors.append(f"{rel}: invalid JSON ({exc})")
                continue
            if rel.startswith("cloudwatch") and len(doc.get("widgets", [])) > 500:
                errors.append(f"{rel}: more than 500 widgets")
            if rel.startswith("grafana"):
                for panel in doc.get("panels", []):
                    if panel["type"] != "row" and not panel.get("targets"):
                        errors.append(f"{rel}: panel '{panel['title']}' has no queries")
    rules = out / "prometheus" / "rules.yaml"
    if rules.exists():
        doc = yaml.safe_load(rules.read_text())
        for g in doc.get("groups", []):
            for r in g.get("rules", []):
                if not r.get("expr") or not r.get("alert"):
                    errors.append(f"prometheus/rules.yaml: rule without alert or expr: {r}")
                if not re.match(r"^\d+[smhd]$", str(r.get("for", "0s"))):
                    errors.append(f"prometheus/rules.yaml: {r.get('alert')}: bad 'for' {r.get('for')}")
                if r.get("labels", {}).get("severity") not in ("page", "ticket", "digest"):
                    errors.append(f"prometheus/rules.yaml: {r.get('alert')}: missing severity label")
                if "${" in r.get("expr", ""):
                    warnings.append(f"prometheus/rules.yaml: {r['alert']} has a placeholder to fill")
        promtool = shutil.which("promtool")
        if promtool:
            res = subprocess.run([promtool, "check", "rules", str(rules)], capture_output=True, text=True, check=False)
            if res.returncode:
                errors.append(f"promtool: {res.stdout.strip()} {res.stderr.strip()}")
        else:
            warnings.append("promtool not installed; ran the built-in rule checks only (install promtool for a full check)")
    errors += _check_patch(out, design)
    for rel in ("metrics-and-alerts.md", "preview/dashboard.html"):
        p = out / rel
        if p.exists():
            text = p.read_text()
            for a in design["alerts"]:
                title = a["title"] if rel.endswith(".md") else html.escape(a["title"])
                if title not in text:
                    errors.append(f"{rel}: alert {a['id']} is missing")
    report = out / "observability-design.md"
    if report.exists():
        text = report.read_text()
        for a in design["alerts"]:
            if a["title"] not in text:
                errors.append(f"observability-design.md: alert {a['id']} is missing from the report")
    return errors, warnings


def _check_patch(out: Path, design: dict) -> list[str]:
    """IaC patch files must only reference resources the inventory knows, or their own."""
    errors: list[str] = []
    inv_path = out / "inventory.json"
    ids = {r["id"] for r in json.loads(inv_path.read_text())["resources"]} if inv_path.exists() else None
    cfn = out / "iac-patch" / "cloudformation-additions.yaml"
    if cfn.exists():
        add = yaml.safe_load(cfn.read_text())
        own = set(add.get("Parameters", {})) | set(add["Resources"]) | {"AWS::Region", "AWS::StackName", "AWS::AccountId"}
        refs: set[str] = set()
        _refs(add["Resources"], refs)
        targets = set(refs)
        for node in json.dumps(add["Resources"]).split('"Fn::GetAtt": [')[1:]:
            targets.add(node.split('"')[1])
        subvars: set[str] = set()
        for r in add["Resources"].values():
            body = ((r.get("Properties") or {}).get("DashboardBody") or {}).get("Fn::Sub")
            if isinstance(body, list):
                subvars |= set(body[1])
        for t in sorted(targets - own):
            if ids is not None and t not in ids:
                errors.append(f"iac-patch/cloudformation-additions.yaml: references {t}, which is not in your template")
        for sub in re.findall(r"\$\{([^}!]+)\}", json.dumps(add["Resources"])):
            if sub not in own and sub not in subvars and (ids is None or sub.split(".")[0] not in ids):
                errors.append(f"iac-patch/cloudformation-additions.yaml: Fn::Sub variable {sub} is undefined")
    patch_dir = out / "iac-patch"
    tf_files = sorted(patch_dir.glob("*.tf")) if patch_dir.exists() else []
    for tf in tf_files:
        text = tf.read_text()
        label = f"iac-patch/{tf.name}"
        if text.count("{") != text.count("}"):
            errors.append(f"{label}: unbalanced braces")
        declared = set(re.findall(r'^resource "([a-z0-9_]+)" "([a-z0-9_]+)"', text, re.M))
        declared_addr = {f"{t}.{n}" for t, n in declared}
        for addr in sorted(set(re.findall(r"\b(aws_[a-z0-9_]+\.[a-z0-9_]+)(?:\[[^\]]*\])?\.[a-z_]+", text)) - declared_addr):
            if ids is not None and not any(i == addr or i.startswith(addr + "[") for i in ids):
                errors.append(f"{label}: references {addr}, which is not in your plan")
        variables = set(re.findall(r'^variable "([a-z0-9_]+)"', text, re.M))
        for v in sorted(set(re.findall(r"\bvar\.([a-z0-9_]+)", text)) - variables):
            errors.append(f"{label}: var.{v} is not declared")
        for tpl in sorted(patch_dir.glob("*.tftpl")):
            passed = set(re.findall(r"^    ([A-Za-z0-9_]+) = ", text, re.M))
            for ph in sorted(set(re.findall(r"\$\{([A-Za-z0-9_]+)\}", tpl.read_text())) - passed):
                errors.append(f"iac-patch/{tpl.name}: ${{{ph}}} is not passed to templatefile")
    errors += _tool_name_leaks(out)
    return errors


def _tool_name_leaks(out: Path) -> list[str]:
    """Generated IaC names resources by the user's pattern and tags them MadeUsing; the tool's name is only the tag value."""
    errors = []
    candidates = [
        out / "cloudwatch" / "alarms.yaml",
        *sorted((out / "iac-patch").glob("*.tf")),
        out / "iac-patch" / "cloudformation-additions.yaml",
    ]
    for path in candidates:
        if not path.exists():
            continue
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if "gaugeloom" in line.lower() and not re.search(r"MadeUsing\s*=\s*\"gaugeloom\"|Value:\s*gaugeloom\s*$|^\s*#", line):
                errors.append(
                    f"{path.relative_to(out)}:{n}: the tool's name is in a name or identifier ({line.strip()[:60]}); use the MadeUsing tag"
                )
    return errors
