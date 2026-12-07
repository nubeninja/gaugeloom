"""Changes to the user's own IaC, for review and approval.

When the user chooses ``integration: existing_iac``, the alarms, topics and dashboard are
rendered in the input's format so they can live next to the resources they watch:

* CloudFormation: ``iac-patch/cloudformation-additions.yaml``, a Parameters and Resources
  block to merge into the template. Dimensions whose value the IaC generates reference the
  resource (``!Ref`` / ``!GetAtt``) instead of becoming parameters.
* Terraform and OpenTofu: ``iac-patch/observability.tf`` and a dashboard template,
  to drop into the module that defines the resources. Dimensions reference resource
  attributes (``aws_lambda_function.orders.function_name``). With Terragrunt the resources of
  one run live in several units, so dimensions become variables and ``terragrunt-unit.hcl``
  shows how a new unit passes them in.
* CDK: synthesized templates are not the source, so no patch is written; the CloudFormation
  stack stays separate and ``iac-patch/changes.md`` gives the CDK property for each fix.

Every file is a proposal. The skill shows ``iac-patch/changes.md`` and edits the user's IaC
only after the user approves each change.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

from . import conventions, generate

# CloudFormation: how a resource exposes the value of a CloudWatch dimension. Used only when
# the IaC does not set the name literally (a literal value is kept as it is).
CFN_DIM = {
    ("lambda_function", "FunctionName"): lambda lid: {"Ref": lid},
    ("sqs_queue", "QueueName"): lambda lid: {"Fn::GetAtt": [lid, "QueueName"]},
    ("dynamodb_table", "TableName"): lambda lid: {"Ref": lid},
    ("rds_instance", "DBInstanceIdentifier"): lambda lid: {"Ref": lid},
    ("rds_cluster", "DBClusterIdentifier"): lambda lid: {"Ref": lid},
    ("load_balancer", "LoadBalancer"): lambda lid: {"Fn::GetAtt": [lid, "LoadBalancerFullName"]},
    ("target_group", "TargetGroup"): lambda lid: {"Fn::GetAtt": [lid, "TargetGroupFullName"]},
    ("apigw_v2_api", "ApiId"): lambda lid: {"Ref": lid},
    ("ecs_cluster", "ClusterName"): lambda lid: {"Ref": lid},
    ("ecs_service", "ServiceName"): lambda lid: {"Fn::GetAtt": [lid, "Name"]},
    ("ec2_instance", "InstanceId"): lambda lid: {"Ref": lid},
    ("state_machine", "StateMachineArn"): lambda lid: {"Ref": lid},
    ("sns_topic", "TopicName"): lambda lid: {"Fn::GetAtt": [lid, "TopicName"]},
}

# Terraform: the resource attribute that holds the dimension value.
TF_DIM = {
    ("lambda_function", "FunctionName"): "function_name",
    ("sqs_queue", "QueueName"): "name",
    ("dynamodb_table", "TableName"): "name",
    ("rds_instance", "DBInstanceIdentifier"): "identifier",
    ("rds_cluster", "DBClusterIdentifier"): "cluster_identifier",
    ("load_balancer", "LoadBalancer"): "arn_suffix",
    ("target_group", "TargetGroup"): "arn_suffix",
    ("apigw_rest_api", "ApiName"): "name",
    ("apigw_v2_api", "ApiId"): "id",
    ("ecs_cluster", "ClusterName"): "name",
    ("ecs_service", "ServiceName"): "name",
    ("ec2_instance", "InstanceId"): "id",
    ("event_rule", "RuleName"): "name",
    ("state_machine", "StateMachineArn"): "arn",
    ("sns_topic", "TopicName"): "name",
}


def supported(fmt: str | None) -> bool:
    return fmt in ("cloudformation", "terraform", "opentofu")


# ---------------------------------------------------------------------------
# CloudFormation
# ---------------------------------------------------------------------------


def _all_dims(design: dict):
    for a in design["alerts"]:
        yield a["dims"]
    for d in design["dashboards"]:
        yield d["dims"]
    for j in design["journeys"]:
        yield j["dims"]


def _rename(node: Any, names: dict[str, str]) -> Any:
    if isinstance(node, dict):
        if set(node) == {"Ref"} and node["Ref"] in names:
            return {"Ref": names[node["Ref"]]}
        return {k: _rename(v, names) for k, v in node.items()}
    if isinstance(node, list):
        return [_rename(v, names) for v in node]
    if isinstance(node, str):
        return re.sub(r"\$\{([A-Za-z0-9]+)\}", lambda m: "${" + names.get(m.group(1), m.group(1)) + "}", node)
    return node


def cloudformation_additions(design: dict) -> dict:
    PREFIX = generate.naming(design)["cfn_prefix"]  # noqa: N806 - a word no existing logical ID starts with
    d = copy.deepcopy(design)
    refs: dict[str, dict] = {}
    for dims in _all_dims(d):
        for dim, v in dims.items():
            fn = CFN_DIM.get((v.get("owner_kind"), dim))
            if v.get("param") and fn and v.get("owner") and not v["param"].startswith(f"{PREFIX}Ref"):
                refs[v["param"]] = fn(v["owner"])
                v["param"] = f"{PREFIX}Ref{v['param']}"
    d["params"] = {k: p for k, p in d["params"].items() if k not in refs}
    tpl = generate.cloudwatch_alarms(d, patch=True)
    synthetic = {f"{PREFIX}Ref{k}": v for k, v in refs.items()}

    def swap(node: Any) -> Any:
        if isinstance(node, dict):
            if set(node) == {"Ref"} and node["Ref"] in synthetic:
                return synthetic[node["Ref"]]
            return {k: swap(v) for k, v in node.items()}
        if isinstance(node, list):
            return [swap(v) for v in node]
        return node

    resources = swap(tpl["Resources"])
    body = resources["Dashboard"]["Properties"]["DashboardBody"]["Fn::Sub"]
    used = {k: v for k, v in synthetic.items() if "${" + k + "}" in body}
    if used:
        resources["Dashboard"]["Properties"]["DashboardBody"]["Fn::Sub"] = [body, used]
    own = set(resources) | set(tpl["Parameters"]) | set(tpl["Outputs"]) | {"HasAlertEmail"}
    names = {k: k if k.startswith(PREFIX) else PREFIX + k for k in own}
    resources = {names[k]: _rename(v, names) for k, v in resources.items()}
    for r in resources.values():
        if "Condition" in r:
            r["Condition"] = names[r["Condition"]]
    params = {names[k]: v for k, v in tpl["Parameters"].items()}
    return {
        "Parameters": params,
        "Conditions": {names["HasAlertEmail"]: _rename(tpl["Conditions"]["HasAlertEmail"], names)},
        "Resources": resources,
        "Outputs": {names[k]: _rename(v, names) for k, v in tpl["Outputs"].items()},
    }


# ---------------------------------------------------------------------------
# Terraform / OpenTofu
# ---------------------------------------------------------------------------


def hcl_str(s: Any) -> str:
    return json.dumps(str(s)).replace("${", "$${").replace("%{", "%%{")


def _tf_id(text: str) -> str:
    return re.sub(r"[^a-z0-9_]", "_", text.lower()).strip("_")


def _ref_ok(address: str) -> bool:
    return bool(address) and not address.startswith("module.") and address.split(".")[0].startswith("aws_")


class _Tf:
    def __init__(self, design: dict):
        self.design = design
        self.vars: dict[str, dict] = {}
        self.nm = generate.naming(design)
        self.word = self.nm["tf_prefix"]
        # Units of a Terragrunt repo are separate root modules: a resource of another unit has no address here.
        self.separate_units = design.get("layout") == "terragrunt" or len(design.get("units") or []) > 1

    def tags(self, indent: str = "  ") -> str:
        return conventions.tf_tags(self.nm, indent)

    def phys(self, key: str, words: tuple[str, ...]) -> str:
        """An HCL string for a physical name, built from the user's own local or variable when their names use one."""
        expr = self.nm["conventions"]["tf"]["name_expr"]
        if expr:
            return '"' + self.nm["separator"].join((expr, *words)) + '"'
        return hcl_str(self.nm["names"][key])

    def dim_expr(self, dim: str, v: dict) -> str:
        attr = TF_DIM.get((v.get("owner_kind"), dim))
        if attr and not self.separate_units and _ref_ok(v.get("owner", "")):
            return f"{v['owner']}.{attr}"
        if v.get("param"):
            p = self.design["params"].get(v["param"], {})
            self.vars[v["param"]] = p
            return f"var.{_tf_id(v['param'])}"
        return hcl_str(v.get("value"))

    def dims(self, dims: dict, indent: str) -> str:
        if not dims:
            return ""
        inner = "\n".join(f"{indent}  {k} = {self.dim_expr(k, v)}" for k, v in dims.items())
        return f"{indent}dimensions = {{\n{inner}\n{indent}}}\n"

    def metric_query(self, qid: str, a: dict, metric: str, stat: str, period: int) -> str:
        return (
            f"  metric_query {{\n    id          = {hcl_str(qid)}\n    return_data = false\n    metric {{\n"
            f"      namespace   = {hcl_str(a['namespace'])}\n      metric_name = {hcl_str(metric)}\n"
            f"      period      = {period}\n      stat        = {hcl_str(stat)}\n{self.dims(a['dims'], '      ')}    }}\n  }}\n"
        )

    @staticmethod
    def expr_query(expr: str, label: str) -> str:
        return f'  metric_query {{\n    id          = "rate"\n    expression  = {hcl_str(expr)}\n    label       = {hcl_str(label)}\n    return_data = true\n  }}\n'


def terraform_files(design: dict) -> dict[str, str]:
    tf = _Tf(design)
    w = tf.word
    topic = {"page": f"aws_sns_topic.{w}_page.arn", "ticket": f"aws_sns_topic.{w}_ticket.arn"}
    blocks: list[str] = []
    for a in design["alerts"]:
        rid = _tf_id(a["id"])
        actions = f"[{topic[a['severity']]}]" if a["severity"] in topic else "[]"
        common = (
            f"  alarm_description   = {hcl_str(generate._description(a))}\n"
            f"  evaluation_periods  = {a.get('evaluation_periods', 1)}\n"
            f"  datapoints_to_alarm = {a.get('datapoints_to_alarm', 1)}\n"
            f"  threshold           = {a['threshold']}\n"
            f"  comparison_operator = {hcl_str(a.get('comparison', 'GreaterThanThreshold'))}\n"
            f"  treat_missing_data  = {hcl_str(a.get('treat_missing_data', 'notBreaching'))}\n"
        )
        tags = tf.tags()
        if a["type"] == "slo_burn":
            children = []
            for which, window in (("long", a["long_window_s"]), ("short", a["short_window_s"])):
                cid = f"{rid}_{which}"
                children.append(cid)
                body = f'resource "aws_cloudwatch_metric_alarm" "{cid}" {{\n  alarm_name          = {hcl_str(a["id"] + "-" + which)}\n'
                body += f"  alarm_description   = {hcl_str(f'Child of {a[chr(105) + chr(100)]} ({generate._dur(window)} window). No actions; the composite alarm notifies.')}\n"
                body += f"  evaluation_periods  = 1\n  datapoints_to_alarm = 1\n  threshold           = {a['threshold']}\n"
                body += '  comparison_operator = "GreaterThanThreshold"\n  treat_missing_data  = "notBreaching"\n' + tags
                slo = a["slo"]
                if slo["mode"] == "average_rate":
                    e = slo["errors"][0]
                    body += tf.expr_query("100 * errors", "error ratio %") + tf.metric_query("errors", a, e["metric"], e["stat"], window)
                else:
                    terms = []
                    for i, e in enumerate(slo["errors"]):
                        body += tf.metric_query(f"e{i}", a, e["metric"], e["stat"], window)
                        terms.append(f"FILL(e{i}, 0)")
                    body += tf.metric_query("total", a, slo["total"]["metric"], slo["total"]["stat"], window)
                    body = body.replace(
                        "  metric_query {", tf.expr_query(f"100 * ({' + '.join(terms)}) / total", "error ratio %") + "  metric_query {", 1
                    )
                blocks.append(body + "}\n")
            rule = " AND ".join(f'ALARM(\\"${{aws_cloudwatch_metric_alarm.{c}.alarm_name}}\\")' for c in children)
            blocks.append(
                f'resource "aws_cloudwatch_composite_alarm" "{rid}" {{\n  alarm_name        = {hcl_str(a["id"])}\n'
                f'  alarm_description = {hcl_str(generate._description(a))}\n  alarm_rule        = "{rule}"\n'
                f"  alarm_actions     = {actions}\n  ok_actions        = {actions}\n{tags}}}\n"
            )
            continue
        body = f'resource "aws_cloudwatch_metric_alarm" "{rid}" {{\n  alarm_name          = {hcl_str(a["id"])}\n{common}'
        if a["type"] == "ratio":
            den = a["denominator"]
            body += tf.expr_query("100 * FILL(errors, 0) / total", f"{a['metric']} per 100 {den['metric']}")
            body += tf.metric_query("errors", a, a["metric"], a["stat"], a["period"])
            body += tf.metric_query("total", a, den["metric"], den["stat"], a["period"])
        else:
            stat_key = "statistic" if a["stat"] in generate.STANDARD_STATS else "extended_statistic"
            body += (
                f"  namespace           = {hcl_str(a['namespace'])}\n  metric_name         = {hcl_str(a['metric'])}\n"
                f"  period              = {a['period']}\n  {stat_key:<19} = {hcl_str(a['stat'])}\n{tf.dims(a['dims'], '  ')}"
            )
        body += f"  alarm_actions       = {actions}\n  ok_actions          = {actions}\n{tags}}}\n"
        blocks.append(body)

    # Dashboard: the CloudFormation-flavoured body uses ${Param} placeholders; templatefile fills them.
    region_var = f"{w}_region"
    email_var = f"{w}_alert_email"
    dash = json.dumps(generate.cloudwatch_dashboard(design, cfn=True), indent=2).replace("${AWS::Region}", "${" + region_var + "}")
    placeholders = sorted(set(re.findall(r"\$\{([A-Za-z0-9_]+)\}", dash)) - {region_var})
    exprs = {}
    for dims in _all_dims(design):
        for dim, v in dims.items():
            if v.get("param") in placeholders:
                exprs[v["param"]] = tf.dim_expr(dim, v)
    tvars = "\n".join(f"    {p} = {exprs.get(p, 'var.' + _tf_id(p))}" for p in placeholders)
    stack = design["stack"]
    head = [
        f"# Alarms, alert topics and a dashboard for {stack}. A proposal: review it, then copy it into the",
        "# module that defines the resources it references. Everything here carries the MadeUsing tag where the resource type allows tags.",
        "",
        f'variable "{email_var}" {{',
        "  type        = string",
        '  default     = ""',
        '  description = "Optional email subscribed to both alert topics"',
        "}",
        "",
        f'variable "{region_var}" {{',
        "  type        = string",
        f"  default     = {hcl_str(design.get('region') or 'us-east-1')}",
        '  description = "Region shown in the dashboard widgets"',
        "}",
        "",
    ]
    for name, p in sorted(tf.vars.items()):
        default = f"\n  default     = {hcl_str(p['default'])}" if p.get("default") else ""
        head += [
            f'variable "{_tf_id(name)}" {{',
            "  type        = string" + default,
            f"  description = {hcl_str(p.get('description', name))}",
            "}",
            "",
        ]
    page_name = tf.phys("page_topic", conventions.TOPIC_WORDS[0])
    ticket_name = tf.phys("ticket_topic", conventions.TOPIC_WORDS[1])
    head += [
        f'resource "aws_sns_topic" "{w}_page" {{\n  name = {page_name}\n{tf.tags()}}}\n',
        f'resource "aws_sns_topic" "{w}_ticket" {{\n  name = {ticket_name}\n{tf.tags()}}}\n',
        f'resource "aws_sns_topic_subscription" "{w}_email" {{\n'
        f'  for_each  = var.{email_var} == "" ? {{}} : {{ page = aws_sns_topic.{w}_page.arn, ticket = aws_sns_topic.{w}_ticket.arn }}\n'
        "  topic_arn = each.value\n"
        '  protocol  = "email"\n'
        f"  endpoint  = var.{email_var}\n}}\n",
    ]
    tpl_name = f"{w}-dashboard.json.tftpl"
    dashboard = (
        f'resource "aws_cloudwatch_dashboard" "{w}" {{\n  dashboard_name = {tf.phys("dashboard", conventions.DASHBOARD_WORDS)}\n'
        f'  dashboard_body = templatefile("${{path.module}}/{tpl_name}", {{\n    {region_var} = var.{region_var}\n'
        + (tvars + "\n" if tvars else "")
        + "  })\n}\n"
    )
    # Variables discovered while rendering the dashboard come after the first pass.
    extra = []
    for name, p in sorted(tf.vars.items()):
        if f'variable "{_tf_id(name)}"' not in "\n".join(head):
            default = f"\n  default     = {hcl_str(p['default'])}" if p.get("default") else ""
            extra += [
                f'variable "{_tf_id(name)}" {{',
                "  type        = string" + default,
                f"  description = {hcl_str(p.get('description', name))}",
                "}",
                "",
            ]
    outputs = (
        f'output "{w}_page_topic_arn" {{\n  value       = aws_sns_topic.{w}_page.arn\n  description = "Subscribe your pager here"\n}}\n\n'
        f'output "{w}_ticket_topic_arn" {{\n  value       = aws_sns_topic.{w}_ticket.arn\n  description = "Subscribe your ticket queue or chat channel here"\n}}\n'
    )
    main = "\n".join(head + extra) + "\n" + "\n".join(blocks) + "\n" + dashboard + "\n" + outputs
    files = {f"iac-patch/{w}.tf": main, f"iac-patch/{tpl_name}": dash + "\n"}
    if tf.separate_units:
        files["iac-patch/terragrunt-unit.hcl"] = terragrunt_unit(design, tf, email_var, region_var)
    return files


def terragrunt_unit(design: dict, tf: _Tf, email_var: str, region_var: str) -> str:
    """A starting point for the Terragrunt unit that calls the new module. Text only: the user's HCL is not read or edited."""
    lines = [
        "# A new Terragrunt unit for the alarms, topics and dashboard. Put it next to your other units, e.g.",
        f"# <env>/<region>/{tf.word}/terragrunt.hcl, and keep the include block your other units use.",
        f"# Put {tf.word}.tf and {tf.word}-dashboard.json.tftpl in the module this unit's `source` points at.",
        "# One unit covers one region (the plans it was designed from: " + (", ".join(design.get("units") or []) or "one") + ").",
        "",
        "terraform {",
        f'  source = "<path or URL of the module that holds {tf.word}.tf>"',
        "}",
        "",
        "# One dependency per unit that owns a watched resource, so Terragrunt orders the runs and passes its outputs:",
        '# dependency "<unit>" {',
        '#   config_path = "../<unit>"',
        "# }",
        "",
        "inputs = {",
        f"  {region_var} = {hcl_str(design.get('region') or 'us-east-1')}",
        f'  {email_var}  = ""   # optional',
    ]
    for name, p in sorted(tf.vars.items()):
        if p.get("default"):
            continue
        lines.append(f"  {_tf_id(name)} = null   # TODO: {p.get('description', name)} (dependency.<unit>.outputs.<output>)")
    lines += ["}", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# The change list the user approves
# ---------------------------------------------------------------------------


def _counts(design: dict) -> dict[str, int]:
    alarms = sum(3 if a["type"] == "slo_burn" else 1 for a in design["alerts"])
    return {"alarms": alarms, "topics": 2, "dashboards": 1}


def _added_rows(design: dict, lang: str, fmt: str) -> list[tuple[str, str, str, str]]:
    """(what, name in AWS, address in your IaC, why) for every resource the patch adds."""
    nm = generate.naming(design)
    names, w, cf = nm["names"], nm["tf_prefix"], nm["cfn_prefix"]
    tf = lang == "terraform"
    page = f"aws_sns_topic.{w}_page" if tf else f"{cf}PageTopic"
    ticket = f"aws_sns_topic.{w}_ticket" if tf else f"{cf}TicketTopic"
    dash = f"aws_cloudwatch_dashboard.{w}" if tf else f"{cf}Dashboard"
    email = f"aws_sns_topic_subscription.{w}_email" if tf else f"{cf}PageTopicEmail, {cf}TicketTopicEmail"
    note = " Dashboards cannot be tagged in Terraform." if tf else ""
    rows = [
        ("SNS topic", names["page_topic"], page, "Where urgent alerts go. Subscribe your pager here."),
        ("SNS topic", names["ticket_topic"], ticket, "Where non-urgent alerts go. Subscribe your ticket queue or chat here."),
        ("SNS subscription", "(optional email)", email, "Only created when an alert email is set."),
        (
            "CloudWatch dashboard",
            names["dashboard"],
            dash,
            "The graphs the designed alerts watch"
            + (", without repeating the ones already on your dashboard." if design.get("existing_dashboards") else ".")
            + note,
        ),
    ]
    return rows


def changes_md(design: dict, inventory: dict | None) -> str:
    fmt = design.get("iac_format") or "cloudformation"
    lang = "terraform" if fmt in ("terraform", "opentofu") else ("cdk" if fmt == "cdk" else "cloudformation")
    nm = generate.naming(design)
    conv = nm["conventions"]
    counts = _counts(design)
    imps = design.get("improvements") or []
    tag = f"{conventions.MADE_USING_KEY} = {conventions.MADE_USING_VALUE}"
    L: list[str] = []
    w = L.append
    w(f"# Proposed changes to your IaC: {design['stack']}\n")
    w("**Nothing has been applied.** Approve each item, or the whole list, and only the approved ones are written to your IaC files.\n")

    w("## At a glance\n")
    w(
        f"- **Added** (item 1): {counts['alarms']} alarms, {counts['topics']} SNS topics and {counts['dashboards']} dashboard, all new. Nothing existing is changed by this item."
    )
    if imps:
        w(
            f"- **Modified** (items 2.1 to 2.{len(imps)}): {len(imps)} change{'s' if len(imps) != 1 else ''} to resources you already have. Each lists the attribute, what it is now and what it becomes."
        )
    else:
        w("- **Modified**: nothing. No existing resource needs a change.")
    w(f"- Every new resource that supports tags carries `{tag}`. No generated name, label or identifier contains the tool's name.\n")

    w("## How the new code follows your IaC\n")
    for line in conv["evidence"]:
        w(f"- Found: {line}.")
    sep = nm["separator"]
    w(
        f"- New names use your pattern: `{nm['names']['page_topic']}`, `{nm['names']['ticket_topic']}`, `{nm['names']['dashboard']}` (prefix `{nm['prefix']}`, separator `{sep}`)."
        + ("" if conv["prefix"] else " No prefix could be read from your names, so the stack name is used; rename if you prefer.")
    )
    if lang == "terraform":
        t = conv["tf"]
        if t["name_expr"]:
            w(
                f"- Physical names are built from `{t['name_expr'].replace('${', '').replace('}', '')}` like yours"
                + (" (assumed, see above: check it)." if t["name_expr_assumed"] else ".")
            )
        w(
            {
                "default_tags": "- Tags: the provider's `default_tags` already add your standard tags, so each resource only sets `MadeUsing`.",
                "reference": f'- Tags: each resource uses `merge({t["tags_ref"]}, {{ MadeUsing = "gaugeloom" }})`, as your resources take tags from `{t["tags_ref"]}`.',
                "literal": "- Tags: your common tags are repeated as literals, plus `MadeUsing`. Replace them with your tags local if you have one.",
                "none": "- Tags: only `MadeUsing`; no common tags were found on your resources.",
            }[t["tags_mode"]]
        )
        w(f"- Resource labels are `{nm['tf_prefix']}_*` (none of your resources use that word).")
        if design.get("layout") == "terragrunt" or len(design.get("units") or []) > 1:
            w(
                f"- Terragrunt: this was designed from {len(design.get('units') or [])} units ({', '.join(design.get('units') or [])}). Units are separate root modules, so dimensions are variables, not resource references. `terragrunt-unit.hcl` shows the unit to add; fill each `null` input from a `dependency` output."
            )
    elif lang == "cloudformation":
        c = conv["cfn"]
        w(f"- Logical IDs start with `{nm['cfn_prefix']}`, a word none of your logical IDs start with.")
        if c["name_lead"]:
            w(f'- Physical names start with `!Sub "{c["name_lead"]}"`, the parameters your own names use.')
        w(
            "- Tags: "
            + (
                "your common tags (parameters included) are repeated on each resource, plus `MadeUsing`."
                if c["tags"]
                else "only `MadeUsing`; no common tags were found on your resources."
            )
        )
    w("")

    w("## 1. Added\n")
    if lang == "cloudformation":
        w(
            "Merge the `Parameters`, `Conditions`, `Resources` and `Outputs` of `cloudformation-additions.yaml` into the template. Generated names are referenced with `!Ref` or `!GetAtt`, so fewer parameters are left to fill.\n"
        )
    elif lang == "terraform":
        w(
            f"Copy `{nm['tf_prefix']}.tf` and `{nm['tf_prefix']}-dashboard.json.tftpl` into the module that defines the resources (use the file layout your module already has: variables with your variables, outputs with your outputs). Run `terraform plan` (or `tofu plan`) yourself and read it before applying.\n"
        )
    else:
        w(
            "A CDK app's source is not in `cdk.out`, so these cannot be added to it. Deploy `cloudwatch/alarms.yaml` as its own stack, or load it into the app with `cloudformation_include.CfnInclude`, and make the fixes below in your constructs.\n"
        )
    w("| What | Name in AWS | In your IaC | Why |\n|---|---|---|---|")
    for what, name, where, why in _added_rows(design, lang, fmt):
        w(f"| {what} | `{name}` | `{where}` | {why} |")
    w("")
    w(
        f"The {len(design['alerts'])} alerts ({counts['alarms']} CloudWatch alarms: each SLO burn-rate alert is a composite alarm plus two child alarms):\n"
    )
    w("| Alert | Severity | Resource | Threshold |\n|---|---|---|---|")
    for a in design["alerts"]:
        w(f"| {a['title']} | {a['severity']} | {a['resource']} | {generate._fmt_threshold(a)} |")
    w("")
    if design.get("existing_dashboards"):
        names = ", ".join(f"`{d.get('name') or d.get('id')}`" for d in design["existing_dashboards"])
        w(f"Your dashboard {names} is **not edited**. The new dashboard holds only the graphs that are not on it yet.\n")

    w("## 2. Modified\n")
    if not imps:
        w("No existing resource is modified.\n")
    for i, imp in enumerate(imps, 1):
        w(f"### 2.{i} {imp['title']} ({imp['priority']})\n")
        w("| Resource | Attribute | Now | After |\n|---|---|---|---|")
        w(f"| `{imp['where']}` | `{imp.get('attribute', '')}` | {imp.get('before', '')} | {imp.get('after', '')} |\n")
        w(f"**Why:** {imp['why']}\n")
        w(f"```{'hcl' if lang == 'terraform' else ('typescript' if lang == 'cdk' else 'yaml')}\n{imp['change'][lang]}\n```\n")

    w("## Not changed\n")
    w("- Every existing alarm, topic, log group and dashboard not listed under 2.")
    w("- Anything that needs an apply or deploy: this list only edits files.\n")
    w("## How to approve\n")
    w(
        "Reply with the item numbers to apply (for example `1, 2.1, 2.3`), `all`, or `none`. Claude edits your files only for the approved items and shows the diff.\n"
    )
    return "\n".join(L)


def write(design: dict, inventory: dict | None) -> dict[str, str]:
    files = {"iac-patch/changes.md": changes_md(design, inventory)}
    fmt = design.get("iac_format")
    if fmt == "cloudformation":
        files["iac-patch/cloudformation-additions.yaml"] = generate.dump_yaml(cloudformation_additions(design))
    elif fmt in ("terraform", "opentofu"):
        files.update(terraform_files(design))
    return files
