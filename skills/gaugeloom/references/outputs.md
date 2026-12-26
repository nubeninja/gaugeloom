# Generated outputs

All files are written under the output directory. Nothing is deployed.

| File | What it is | How the user uses it |
|---|---|---|
| `cloudwatch/alarms.yaml` | CloudFormation template: metric alarms, metric-math ratio alarms, composite SLO alarms, `PageTopic` and `TicketTopic`, optional email subscription, and the dashboard | `aws cloudformation deploy --template-file cloudwatch/alarms.yaml --stack-name <stack>-observability --parameter-overrides AlertEmail=... <Params>=...` |
| `cloudwatch/dashboard.json` | The same dashboard body on its own, with the region from the plan or `--region` (us-east-1 if neither) | `aws cloudwatch put-dashboard --dashboard-name X --dashboard-body file://cloudwatch/dashboard.json` |
| `prometheus/rules.yaml` | Prometheus alerting rules over YACE metrics, with `severity`, `resource` and `signal` labels and `summary`, `description`, `action` and `threshold` annotations | `promtool check rules`, then load into Prometheus |
| `prometheus/yace.yaml` | YACE (v1alpha1) discovery jobs, one per namespace, with the statistics the rules and panels need. Skipped when the user already runs another exporter | Run YACE with it. It needs `tag:GetResources` and `cloudwatch:GetMetricData` |
| `prometheus/alertmanager.yaml` | Routes for `page`, `ticket` and `digest` | Merge it into the Alertmanager config and fill the receivers |
| `grafana/dashboard.json` | Grafana dashboard (schema 39) with a `datasource` variable, a text variable for each parameter, journey SLO rows first, then golden-signal rows for each resource | Dashboards, New, Import |
| `preview/dashboard.html` | A self-contained page laid out like the dashboards (journeys, then one section per resource), with sample data, each alert's threshold line and severity, and a table view. Written for every design | Open it in a browser to see what will be watched before deploying anything |
| `metrics-and-alerts.md` | Every dashboard metric (what it tells you, statistic, whether it alerts) and every alert (fires when, why, first action, source). Written for every design | Share with the team; onboarding for on-call |
| `iac-patch/changes.md` | When `integration` is `existing_iac`: the review explanation. At a glance (counts), how the new code follows your IaC (name prefix and separator, tag style, which names are assumed), **1. Added** (every new resource with name and tags), **2. Modified** (each fix with the attribute, what it is now and what it becomes), what is not changed, how to approve | Approve items by number; only those are applied |
| `iac-patch/cloudformation-additions.yaml` | CloudFormation input: Parameters, Conditions, Resources and Outputs to merge. Logical IDs start with `Observability`; names use the repo's prefix (a `!Sub` on the same parameters) and every taggable resource has a `Tags` list ending in `MadeUsing: gaugeloom` | Merge into the template after approval |
| `iac-patch/observability.tf`, `observability-dashboard.json.tftpl` | Terraform or OpenTofu input: SNS topics, alarms (metric math and composite SLO alarms included) and the dashboard, with dimensions referencing resource attributes. Names use the repo's prefix and separator; tags are `merge(local.<repo tags>, { MadeUsing = "gaugeloom" })`, or `MadeUsing` alone when the provider sets `default_tags` | Copy into the module that defines the resources, in your own file layout; run `plan` yourself |
| `iac-patch/terragrunt-unit.hcl` | Terragrunt repos where each unit is its own root module: a snippet for a new observability unit, with the dimensions as inputs (a unit cannot reference another unit's resources) | Adapt to your `root.hcl` and `dependency` blocks |
| `observability-design.md` | The report: existing observability and improvements, summary, journeys, alerts by severity, alerts left out and why, Tier 2 suggestions, IaC risks, assumptions, parameters, verification notes, deploy commands | Read it and share it for review |
| `design.json` | The full design model | Traceability, diffs between runs |
| `inventory.json`, `answers-used.yaml` | Inputs as used | Re-running and audits |

## Review before code

`design --preview` writes only `preview/dashboard.html`, `metrics-and-alerts.md`, `observability-design.md`
and `design.json`. The preview is drawn as CloudWatch or Grafana from `dashboard_home`, on the same
24-column grid as the generated dashboard. Changes are asked for in chat: Claude writes
`edits.json` (`references/review.md`, "Changing an alert"); a file from the page's Export edits button works
too, but do not send users there. `run.py learn OUT OUT/edits.json [--generalize]` writes `overrides.yaml` (per-alert edits, plus learned rules
for every alert on the same resource type and metric). Overrides are applied on the next `design` and
are exempt from the alert budget. design.json records a hash of each generated code file; a re-run
refuses to overwrite a file you changed unless `--force` is passed.

## Parameters

IaC cannot know some dimension values because they hold generated IDs:

- ALB `LoadBalancer`: `app/<name>/<id>`
- target group: `targetgroup/<name>/<id>`
- HTTP API `ApiId`
- EC2 `InstanceId`
- Step Functions `StateMachineArn`
- names generated by CloudFormation or CDK

Each one becomes:

- a CloudFormation parameter
- a Grafana text variable
- a regex in Prometheus when its shape is documented (for example `app/prod-web-alb/.*`), or a
  `${Param}` placeholder in rules otherwise

The check step warns about each one.

When the user deploys alarms in the same stack as the resources, they can replace the parameter
with `!GetAtt Alb.LoadBalancerFullName` or `!GetAtt Tg.TargetGroupFullName`.

## CloudWatch limits respected

- The period is 10, 20 or 30 seconds, or a multiple of 60.
- The period times the evaluation periods is at most one day.
- `DatapointsToAlarm` is at most the evaluation periods.
- Percentiles use `ExtendedStatistic`.
- An alarm description is at most 1024 characters.
- A dashboard has at most 500 widgets.

## YACE caveats

- Job `type` uses the namespace form (`AWS/SQS`). Since v0.59.0 aliases such as `sqs` are
  rejected.
- Metric names follow the exporter's naming code:
  - `aws_` + the namespace + the snake-case metric + the statistic
  - acronym runs are not split (`cpuutilization`)
  - a digit before an uppercase letter is split (`5_xx`)
  - `%` becomes `_percent`

  Only `aws_ec2_cpuutilization_maximum` is confirmed by YACE's README. Check one scrape.
- Labels are `dimension_<Name>` with the default settings. With `-labels-snake-case` they change,
  and the rules need editing.
- `searchTags` filters on `Environment` when the stack has one environment tag.

## Not generated (v0.1)

- CDK constructs (CDK gets `iac-patch/changes.md` with construct properties, and the separate
  CloudFormation stack)
- Terraform patches for resources inside child modules (they fall back to literal names or variables)
- Datadog
- Logs and traces
- Per-route metrics (suggested as Tier 2 instead)

## Names and tags

Generated resources never contain the tool name. Names, logical IDs, labels, SNS topic names, the dashboard
title and Prometheus group names come from the prefix and separator found in the user's own resources
(`conventions` in `inventory.json`). The tag `MadeUsing = gaugeloom` is the only mark of origin. Not
taggable: Terraform `aws_cloudwatch_dashboard`, SNS subscriptions (both formats). A `local.x` used in a name
has no value in a plan, so the prefix is inferred from the names that were built with it and `changes.md`
marks it "assumed".
