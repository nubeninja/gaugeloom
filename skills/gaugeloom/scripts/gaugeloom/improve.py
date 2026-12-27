"""Improvements to observability the IaC already has.

Each improvement names the resource it changes, why, and the exact change in the input's
own format (CloudFormation, Terraform, or a CDK hint). Nothing here edits the user's files:
the skill shows the list and applies only what the user approves.
"""

from __future__ import annotations

import re
from typing import Any

# CloudWatch Logs accepts only these retention values (days).
RETENTION_DAYS = [1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653]

# Access log format: $context variables available on both REST and HTTP APIs.
ACCESS_LOG_FIELDS = {
    "requestId": "$context.requestId",
    "ip": "$context.identity.sourceIp",
    "requestTime": "$context.requestTime",
    "httpMethod": "$context.httpMethod",
    "status": "$context.status",
    "responseLength": "$context.responseLength",
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def retention(days: Any) -> int:
    """The smallest valid retention that keeps logs at least `days` (default 30)."""
    try:
        want = int(days)
    except (TypeError, ValueError):
        return 30
    return next((d for d in RETENTION_DAYS if d >= want), RETENTION_DAYS[-1])


def build(designer, result: dict) -> list[dict]:
    inv = designer.inv
    ids = designer.ids
    out: list[dict] = []
    separate = result["integration"] == "separate_stack"
    nm = result.get("naming") or {}
    tfw, cfw = nm.get("tf_prefix", "observability"), nm.get("cfn_prefix", "Observability")
    topic_cfn = "!ImportValue <alerts stack>-TicketTopicArn" if separate else f"!Ref {cfw}TicketTopic"
    topic_tf = f"var.{tfw}_ticket_topic_arn" if separate else f"aws_sns_topic.{tfw}_ticket.arn"
    existing_topics = [r["label"] for r in inv["resources"] if r["kind"] == "sns_topic" and "alert" in r["label"].lower()]

    # 1. Existing alarms that notify nobody.
    for a in inv.get("existing_alarms") or []:
        if a.get("has_actions"):
            continue
        name = a.get("name") or a["id"]
        hint = f" You already have the topic {existing_topics[0]}; you can point it there instead." if existing_topics else ""
        if "actions_disabled" in (a.get("silent_because") or []):
            # Listing a topic here would replace the user's own actions, so it is added only when there are none.
            empty = "no_actions" in a["silent_because"]
            out.append(
                {
                    "id": f"{_slug(name)}-enable-actions",
                    "type": "fix_alarm",
                    "priority": "recommended",
                    "target": name,
                    "where": a["id"],
                    "attribute": "actions_enabled" + (", alarm_actions, ok_actions" if empty else ""),
                    "before": "false" + (", with no actions listed" if empty else ""),
                    "after": "true" + (", with the ticket topic" if empty else ""),
                    "title": f"Alarm {name} notifies nobody",
                    "why": "Its actions are switched off, so it changes state in the console and nobody hears about it."
                    + (" It also lists no alarm actions." + hint if empty else " If it is muted on purpose, leave it and note why."),
                    "change": {
                        "cloudformation": f"# in {a['id']}.Properties\nActionsEnabled: true"
                        + (f"\nAlarmActions:\n  - {topic_cfn}\nOKActions:\n  - {topic_cfn}" if empty else ""),
                        "terraform": f"# in {a['id']}\nactions_enabled = true"
                        + (f"\nalarm_actions = [{topic_tf}]\nok_actions = [{topic_tf}]" if empty else ""),
                        "cdk": "actionsEnabled: true"
                        + (
                            "; then alarm.addAlarmAction(new cw_actions.SnsAction(topic)); alarm.addOkAction(new cw_actions.SnsAction(topic));"
                            if empty
                            else ""
                        ),
                    },
                }
            )
            continue
        out.append(
            {
                "id": f"{_slug(name)}-add-actions",
                "type": "fix_alarm",
                "priority": "recommended",
                "target": name,
                "where": a["id"],
                "attribute": "alarm_actions, ok_actions",
                "before": "none (no action on any state change)",
                "after": "the ticket topic",
                "title": f"Alarm {name} notifies nobody",
                "why": "It has no alarm actions, so it changes state in the console and nobody hears about it." + hint,
                "change": {
                    "cloudformation": f"# in {a['id']}.Properties\nAlarmActions:\n  - {topic_cfn}\nOKActions:\n  - {topic_cfn}",
                    "terraform": f"# in {a['id']}\nalarm_actions = [{topic_tf}]\nok_actions    = [{topic_tf}]",
                    "cdk": "alarm.addAlarmAction(new cw_actions.SnsAction(topic)); alarm.addOkAction(new cw_actions.SnsAction(topic));",
                },
            }
        )

    # 2. Existing alarms whose threshold or statistic differs from the design.
    for m in designer.existing_matches:
        a, alarm, res = m["existing"], m["alarm"], m["resource"]
        if alarm.get("type", "metric") != "metric" or m["threshold"] is None or a.get("threshold") is None:
            continue
        notes = []
        if a.get("comparison") and a["comparison"] != alarm["comparison"]:
            notes.append(f"comparison is {a['comparison']}, the design uses {alarm['comparison']}")
        designed, current = float(m["threshold"]), float(a["threshold"])
        if designed and abs(current - designed) / abs(designed) > 0.2:
            notes.append(f"threshold is {a['threshold']}, the design suggests {m['threshold']} ({m['threshold_why']})")
        if a.get("stat") and a["stat"] != alarm["stat"]:
            notes.append(f"statistic is {a['stat']}, the design uses {alarm['stat']}")
        if not notes:
            continue
        name = a.get("name") or a["id"]
        prop_cfn, prop_tf = (
            ("Statistic", "statistic")
            if alarm["stat"] in ("Average", "Sum", "Minimum", "Maximum", "SampleCount")
            else ("ExtendedStatistic", "extended_statistic")
        )
        out.append(
            {
                "id": f"{_slug(name)}-review",
                "type": "review_threshold",
                "priority": "optional",
                "target": name,
                "where": a["id"],
                "attribute": "threshold, comparison_operator, statistic",
                "before": f"{a.get('threshold')} / {a.get('comparison') or 'same'} / {a.get('stat') or 'same'}",
                "after": f"{m['threshold']} / {alarm['comparison']} / {alarm['stat']}",
                "title": f"Review alarm {name} on {res['label']} {alarm['metric']}",
                "why": "; ".join(notes) + ". Keep yours if it reflects a baseline you trust.",
                "change": {
                    "cloudformation": f"# in {a['id']}.Properties\nThreshold: {m['threshold']}\nComparisonOperator: {alarm['comparison']}\n{prop_cfn}: {alarm['stat']}",
                    "terraform": f'# in {a["id"]}\nthreshold           = {m["threshold"]}\ncomparison_operator = "{alarm["comparison"]}"\n{prop_tf} = "{alarm["stat"]}"',
                    "cdk": f"threshold: {m['threshold']}, comparisonOperator: ComparisonOperator.{_cdk_enum(alarm['comparison'])}",
                },
            }
        )

    # 3. Log groups that keep logs forever.
    days = retention(
        (result["answers"].get("compliance") or {}).get("retention_days") if isinstance(result["answers"].get("compliance"), dict) else None
    )
    for lg in (inv.get("observability") or {}).get("log_groups") or []:
        if lg.get("retention_days"):
            continue
        name = lg.get("name") or lg["id"]
        out.append(
            {
                "id": f"{_slug(name)}-retention",
                "type": "setting",
                "priority": "recommended",
                "target": name,
                "where": lg["id"],
                "attribute": "retention_in_days",
                "before": "not set (logs are kept forever)",
                "after": f"{days} days",
                "title": f"Log group {name} keeps logs forever",
                "why": f"No retention is set, so storage grows without limit. {days} days "
                + ("matches your compliance answer." if days != 30 else "is a common default; raise it if an audit rule needs longer."),
                "change": {
                    "cloudformation": f"# in {lg['id']}.Properties\nRetentionInDays: {days}",
                    "terraform": f"# in {lg['id']}\nretention_in_days = {days}",
                    "cdk": f"retention: logs.RetentionDays.{_cdk_days(days)}",
                },
            }
        )

    # 4. API stages on a journey with no access logs.
    journey_res = {j["resource"] for j in result["journeys"]}
    fmt_json = "{" + ", ".join(f'"{k}": "{v}"' for k, v in ACCESS_LOG_FIELDS.items()) + "}"
    for rel in inv["relations"]:
        if rel["rel"] != "stage_of" or rel["from"] not in ids or rel["to"] not in ids:
            continue
        stage, api = ids[rel["from"]], ids[rel["to"]]
        if stage["props"].get("access_logs") or api["label"] not in journey_res:
            continue
        prop = "AccessLogSettings" if api["kind"] == "apigw_v2_api" else "AccessLogSetting"
        out.append(
            {
                "id": f"{_slug(api['label'])}-{_slug(stage['label'])}-access-logs",
                "type": "setting",
                "priority": "recommended",
                "target": f"{api['label']} stage {stage['name'] or stage['label']}",
                "where": stage["id"],
                "attribute": prop,
                "before": "not set",
                "after": "JSON access log to a log group (the log group is not created here)",
                "title": f"{api['label']}: no access logs on a journey's entry point",
                "why": "When the 5xx SLO alert fires, access logs show which requests failed and from where. Needs a log group (with retention).",
                "change": {
                    "cloudformation": f"# in {stage['id']}.Properties\n{prop}:\n  DestinationArn: !GetAtt <AccessLogGroup>.Arn\n  Format: '{fmt_json}'",
                    "terraform": f"# in {stage['id']}\naccess_log_settings {{\n  destination_arn = aws_cloudwatch_log_group.<access_logs>.arn\n  format          = jsonencode({fmt_json.replace(': ', ' = ')})\n}}",
                    "cdk": "accessLogDestination: new apigw.LogGroupLogDestination(logGroup), accessLogFormat: apigw.AccessLogFormat.jsonWithStandardFields()",
                },
            }
        )

    # 5. ECS clusters running services without Container Insights (optional: it costs money).
    for r in inv["resources"]:
        if r["kind"] != "ecs_cluster" or r["props"].get("container_insights"):
            continue
        if not any(x["rel"] == "runs_on" and x["to"] == r["id"] for x in inv["relations"]):
            continue
        out.append(
            {
                "id": f"{_slug(r['label'])}-container-insights",
                "type": "setting",
                "priority": "optional",
                "target": r["label"],
                "where": r["id"],
                "attribute": "setting containerInsights",
                "before": "off",
                "after": "enabled (billed as custom metrics)",
                "title": f"{r['label']}: Container Insights is off",
                "why": "Task-level CPU, memory and running-task counts need it (the Tier 2 task-count suggestion relies on it). It is billed as custom metrics.",
                "change": {
                    "cloudformation": f"# in {r['id']}.Properties\nClusterSettings:\n  - Name: containerInsights\n    Value: enabled",
                    "terraform": f'# in {r["id"]}\nsetting {{\n  name  = "containerInsights"\n  value = "enabled"\n}}',
                    "cdk": "containerInsights: true",
                },
            }
        )

    # 6. No tracing anywhere on a journey's functions (optional).
    if not any(r["props"].get("tracing") for r in inv["resources"] if r["kind"] == "lambda_function"):
        for r in inv["resources"]:
            if r["kind"] != "lambda_function" or not r["props"].get("behind_api"):
                continue
            sam = r["source_type"] == "AWS::Serverless::Function"
            out.append(
                {
                    "id": f"{_slug(r['label'])}-tracing",
                    "type": "setting",
                    "priority": "optional",
                    "target": r["label"],
                    "where": r["id"],
                    "attribute": "tracing_config",
                    "before": "off",
                    "after": "Active",
                    "title": f"{r['label']}: no X-Ray tracing",
                    "why": "A trace shows which downstream call made a slow or failed request slow or failed. The role needs xray:PutTraceSegments (AWSXRayDaemonWriteAccess).",
                    "change": {
                        "cloudformation": f"# in {r['id']}.Properties\n" + ("Tracing: Active" if sam else "TracingConfig:\n  Mode: Active"),
                        "terraform": f'# in {r["id"]}\ntracing_config {{\n  mode = "Active"\n}}',
                        "cdk": "tracing: lambda.Tracing.ACTIVE",
                    },
                }
            )
    return out


def _cdk_enum(op: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", op).upper()


def _cdk_days(days: int) -> str:
    names = {1: "ONE_DAY", 3: "THREE_DAYS", 5: "FIVE_DAYS", 7: "ONE_WEEK", 14: "TWO_WEEKS", 30: "ONE_MONTH", 60: "TWO_MONTHS", 90: "THREE_MONTHS",
             120: "FOUR_MONTHS", 150: "FIVE_MONTHS", 180: "SIX_MONTHS", 365: "ONE_YEAR", 400: "THIRTEEN_MONTHS", 545: "EIGHTEEN_MONTHS",
             731: "TWO_YEARS", 1096: "THREE_YEARS", 1827: "FIVE_YEARS", 2192: "SIX_YEARS", 2557: "SEVEN_YEARS", 2922: "EIGHT_YEARS",
             3288: "NINE_YEARS", 3653: "TEN_YEARS"}  # fmt: skip
    return names.get(days, "ONE_MONTH")
