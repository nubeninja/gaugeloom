# CLAUDE.md

Guidance for Claude Code working in this repository.

## What gaugeloom is

gaugeloom is an open-source Claude skill that reads infrastructure as code, asks 10 discovery
questions, and designs the dashboards, alerts and metric choices for that infrastructure. It
attacks alert fatigue from the front: design alerts correctly the first time.

The full plan, with tables for metrics, questions, outputs, eval and risks, is in
[docs/PLAN.md](docs/PLAN.md). Read it before starting any task from the task list.

## Working rules (from Parth, non-negotiable)

- Address Parth by name in every reply and every response to a command.
- Never run a delete or destroy action (files, branches, cloud resources, git history) without
  Parth's explicit confirmation.
- Be blunt about value. Parth wants frank opinions on how impressive or useful something is.
- Stay inside the v0.1 scope below. Push anything else to "Later" in docs/PLAN.md.
- Never touch a live AWS account. Never run `aws`, `terraform apply`, `tofu apply`,
  `cdk deploy` or any equivalent. The skill works from IaC and interview answers only.
- Never put a Tier 2 (custom) metric in an alert until the user has accepted it.
- Check every metric name and statistic against the AWS documentation before it enters the
  metric map. One wrong name gives a silently empty dashboard.
- Do the prior-art scan first. If a close match exists, report it before building.

## v0.1 scope

| Area | In v0.1 | Later |
|---|---|---|
| IaC input | CloudFormation, CDK (after `cdk synth`), Terraform and OpenTofu (plan JSON) | Pulumi, Bicep, Kubernetes |
| Cloud | AWS | Azure, GCP |
| Metrics | Tier 1: CloudWatch default metrics. Tier 2: suggested custom metrics | Logs, traces, app metrics |
| Outputs | CloudWatch dashboard + alarms; Prometheus rules + YACE config; Grafana dashboard | Output in the input's IaC; Datadog |
| Interview | 10 fixed questions | Adaptive follow-ups |

Non-goals: no live account access, no cost estimate beyond a cost flag per custom metric, no
automatic apply of dashboards or alarms.

## Architecture

```
CloudFormation ─┐
CDK (synth) ────┴─> CFN reader ─┐
                                ├─> inventory ─┐
Terraform ──────┐               │              ├─> designer ─┬─> CloudWatch generator
OpenTofu ───────┴─> plan reader ┘  metric map ─┤             ├─> Prometheus + YACE generator
                                   answers ────┘             ├─> Grafana generator
                                                             └─> observability-design.md
```

- Two readers, four formats. CDK shares the CloudFormation reader. OpenTofu shares the
  Terraform reader, because `terraform show -json` and `tofu show -json` emit the same plan JSON.
  Never parse HCL by hand.
- **The inventory is the contract.** The same architecture in all four formats must produce an
  identical inventory (the parity test). Unresolved values are flagged, never guessed.
- **The metric map is reviewed data, not a prompt**: one YAML entry per AWS resource type with
  Tier 1 metrics, Tier 2 suggestions and the reason behind each alert.
- The designer applies the interview answers to the inventory and map and enforces an alert
  budget (default about 15 per stack).

## Design rules the code must enforce

- Tier 1 metrics go into dashboards and alarms by default.
- Each Tier 2 suggestion states metric name, how to emit it (CloudWatch agent, EMF or log metric
  filter), a cost flag and the reason. Do not quote CloudWatch prices; point to current pricing.
- Unaccepted Tier 2 panels are marked "needs custom metric".
- Every alert names the responder's action. No action, no alert.
- Dashboard layout: top row for user journeys and their SLOs, then one row per resource type,
  with Tier 2 panels visibly flagged.
- Interview: ask all 10 questions in one message with a suggested default beside each; save the
  answers as YAML next to the output so reruns are comparable.

## Proposed repo layout

Not built yet; change it if a better shape appears, and update this section when you do.

```
skills/gaugeloom/SKILL.md     the skill entry point
gaugeloom/readers/            cfn.py, tfplan.py
gaugeloom/inventory.py        inventory schema + builder
gaugeloom/designer.py         applies answers, map, alert budget
gaugeloom/generators/         cloudwatch.py, prometheus.py, grafana.py, report.py
data/metric-map/              one YAML per AWS resource type
data/questions.yaml           the 10 discovery questions
fixtures/<arch>/<format>/     3 reference architectures x 4 formats
tests/                        parity, generator and output-validity tests
eval/                         eval harness and baseline comparison
.claude-plugin/               plugin.json and the gaugeloom-solo marketplace
```

## Commands

Language is an open decision; Python is assumed. Fill these in once the toolchain exists.

- Tests: `pytest` (TBD)
- Prometheus rule check: `promtool check rules prometheus/rules.yaml`
- Plan JSON for fixtures: `terraform show -json plan.out` / `tofu show -json plan.out`
- CDK template: `cdk synth` (never `cdk deploy`)

## Distribution

- Repo: github.com/pmewada-nubeninja/gaugeloom. Repo, plugin and skill folder are all named
  `gaugeloom`.
- Armory lists it with a GitHub source entry and holds no copy.
- This repo also ships its own marketplace named `gaugeloom-solo`. Install from armory or from
  the repo, never both, or the skill loads twice.
- Marketplace names must avoid npm, pip, uv, cargo, github and gh.

## Open decisions (ask Parth, do not decide silently)

- Stay under pmewada-nubeninja or move to the nubeninja org before the first armory listing.
- Python or another language for the scripts.
- Whether EKS belongs in v0.1, given how little default CloudWatch offers there.
- The one-line differentiator, after the prior-art scan.
