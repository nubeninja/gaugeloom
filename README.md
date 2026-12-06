# gaugeloom

A Claude skill for DevOps and SRE teams. It reads your AWS infrastructure as code, asks only what
the code cannot tell it, and designs the alerts, dashboards and metrics your stack needs. Every
alert comes with a reason and a first action for the responder.

```
IaC (CloudFormation / CDK / Terraform / OpenTofu)
  → inventory (resources, relations, routes)      deterministic, offline
  → at most 10 questions chosen from that inventory
  → design: SLO burn-rate alerts first, verified AWS metrics next, alert budget enforced
  → CloudWatch stack  ·  Prometheus rules + YACE  ·  Grafana dashboard  ·  design report
  → offline checks
```

> **Status: alpha (v0.1.0-alpha.1).** The engine runs end to end on the reference fixtures and the
> tests pass. The baseline eval and runs on real-world stacks have not been done yet; see
> [docs/PLAN.md](docs/PLAN.md).

## Why it exists

Most alert sets are copied from a blog post or switched on as console defaults. They page on CPU
and miss the queue that stopped moving. gaugeloom starts from what you actually deployed:

- **It reads the IaC, so it asks less.** A stack with a queue gets a staleness question. A
  database gets RTO and RPO. A cron job gets a missed-run question. A three-tier stack never hears
  about queues. It never asks what the code already says.
- **It pages on symptoms.** Journey SLOs get multiwindow burn-rate alerts (14.4x and 6x).
  Cause alerts become tickets unless the problem is definite and imminent, like a full disk or no
  healthy targets.
- **Thresholds come from your stack.** Lambda duration is checked against its timeout. RDS storage
  alerts at 10% of its allocated size. Queue age uses your staleness answer, replica lag your RPO,
  and outage windows your RTO.
- **It has an alert budget.** The default is 15 alerts. Alerts over the budget stay on the
  dashboard and the report lists them. Alerts that a journey SLO already covers are skipped, with
  the reason.
- **Metric names are verified.** Every metric, dimension set and statistic was checked against AWS
  documentation. The check found three places where AWS's own recommended-alarms page gives
  dimensions that never receive data: DynamoDB SystemErrors, the ECS Service Connect metrics, and
  the SNS SMS metrics.
- **It builds on what you already have.** Alarms, dashboards, log groups, X-Ray, Container
  Insights, canaries, and Datadog, New Relic or OpenTelemetry agents in the IaC are detected and
  never duplicated. Weak spots become a numbered list of fixes (an alarm that notifies nobody, logs
  kept forever, no access logs on an SLO entry point), each with the exact change in your format.
  With nothing in the IaC, it asks what you run elsewhere so it does not double-alert.
- **It writes into your IaC, with your approval.** Alarms come as CloudFormation resources or
  Terraform/OpenTofu HCL that reference your resources (`!GetAtt WebAlb.LoadBalancerFullName`,
  `aws_lb.web.arn_suffix`), so generated names need no parameters. Only approved items are applied.
- **You see it before you deploy it.** A self-contained dashboard preview shows every panel and
  where each alert fires, and a catalog explains every metric and alert in plain language.
- **Custom metrics cost money, so they are suggestions only.** Each Tier 2 metric comes with how
  to emit it and a cost flag. None of them alert until you accept them.

It never touches your AWS account and never applies anything.

## What you get

For the serverless reference stack (API Gateway, 4 Lambda functions, SQS with a DLQ, DynamoDB, a
nightly schedule), [examples/serverless-api](skills/gaugeloom/examples/serverless-api) contains:

| File | Contents |
|---|---|
| `observability-design.md` | 15 alerts (3 page, 12 ticket), each with threshold, reason, first action and source; 4 more held back by the budget; 3 Tier 2 suggestions; one IaC risk (an async Lambda with no DLQ) |
| `cloudwatch/alarms.yaml` | One deployable CloudFormation stack: alarms, composite SLO alarms, page and ticket SNS topics, dashboard |
| `prometheus/rules.yaml`, `yace.yaml`, `alertmanager.yaml` | Rules over YACE metrics, exporter config, routing by severity |
| `grafana/dashboard.json` | SLO row first, then golden signals per resource |
| `preview/dashboard.html`, `metrics-and-alerts.md` | A visual preview of the dashboards (sample data) and a plain-language catalog of every metric and alert |

[examples/three-tier-terraform](skills/gaugeloom/examples/three-tier-terraform) runs on a Terraform plan that already has an alarm and a log group, and adds `iac-patch/`: HCL alarms that reference the plan's resources, plus the fixes to approve.

## Use it

Install the plugin, from armory or from this repo but not both:

```
/plugin marketplace add nubeninja/gaugeloom
/plugin install gaugeloom@gaugeloom-solo
```

Then ask Claude something like: *"Design alerts and dashboards for this Terraform stack"*, *"What
should we monitor in our CDK app?"* or *"Give me SLO alerts for our API"*.

The engine also runs on its own (Python 3.10+, PyYAML):

```bash
GL="python3 skills/gaugeloom/scripts/run.py"
terraform show -json > state.json           # applied stack; or a plan JSON, or: npx cdk synth
$GL inventory state.json -o inventory.json
$GL questions inventory.json -o out          # writes questions.yaml and an answers.yaml template
$GL design inventory.json out/answers.yaml -o out --preview   # review preview/dashboard.html
$GL design inventory.json out/answers.yaml -o out             # after approval: the code
```

## Scope (v0.1)

| | Supported | Later |
|---|---|---|
| Input | CloudFormation, CDK (`cdk synth`), Terraform and OpenTofu (state or plan JSON), basic SAM | Pulumi, Bicep, Kubernetes |
| Resources | Lambda, SQS, DynamoDB, RDS and Aurora, ALB and target groups, API Gateway REST and HTTP, ECS services, EC2, EventBridge schedules, Step Functions, SNS | EKS, ElastiCache, Kinesis, CloudFront |
| Output | CloudWatch (CloudFormation), Prometheus with YACE, Grafana | Output in the input's own IaC language, Datadog |

## Develop

```bash
python -m pytest        # 40 tests: four-format parity, question snapshots, answer sensitivity, budgets, outputs
ruff check skills tests
```

How to add a resource type or a question:
[skills/gaugeloom/references/extending.md](skills/gaugeloom/references/extending.md).

## License

Apache 2.0. See [LICENSE](LICENSE).
