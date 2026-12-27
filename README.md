<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/images/hero-light.svg">
    <img src="docs/images/hero-light.svg" alt="gaugeloom: AWS alerts and dashboards, designed from your infrastructure code. A Claude Code plugin." width="880">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/nubeninja/gaugeloom/actions/workflows/test.yml"><img src="https://github.com/nubeninja/gaugeloom/actions/workflows/test.yml/badge.svg" alt="CI status"></a>
  <a href="https://github.com/nubeninja/gaugeloom/actions/workflows/security.yml"><img src="https://github.com/nubeninja/gaugeloom/actions/workflows/security.yml/badge.svg" alt="Security checks status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License: Apache-2.0"></a>
</p>

# gaugeloom

The plugin reads your repository's AWS infrastructure code, asks only what the code can't tell it,
and designs the alerts, dashboards and metrics your stack needs.

It reads Terraform, OpenTofu, Terragrunt, CloudFormation and CDK, and it writes CloudWatch,
Prometheus and Grafana configuration. Every alert comes with a reason, its threshold's source and
a first action for the person on call. It never touches your AWS account.

> **Status: beta.** It has been tested on two real Terraform stacks. Known limits are under [Limits](#limits)
> and in the [roadmap](docs/ROADMAP.md).

## What it makes

- **A budgeted alert set.** SLO burn-rate alerts on user journeys come first, then verified AWS
  metrics. You get 15 notifying alerts by default, and the rest go to the dashboard with the reason.
- **Dashboards.** CloudWatch or Grafana, with the SLO row first and golden signals per resource below it.
- **Prometheus rules.** They run over YACE, with Alertmanager routing by severity.
- **An IaC patch.** It's written in your own CloudFormation or Terraform style, and it fixes what
  you already have: an alarm that notifies nobody, logs kept forever, missing access logs.
- **A preview page.** You review it before any code is written and ask in chat for changes. It
  comes with a plain-language catalog of every metric and alert.

## Quick start

Run these commands in Claude Code:

```
/plugin marketplace add nubeninja/gaugeloom
/plugin install gaugeloom@gaugeloom-solo
```

Then open the repository you want to monitor and run:

```
/gaugeloom:quick       # a first look without the interview, preview only
/gaugeloom:design      # the full run: interview, preview, code after you approve
```

Or ask in plain words: "Design alerts and dashboards for this Terraform stack."

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/images/how-it-works-light.svg">
    <img src="docs/images/how-it-works-light.svg" alt="Five steps: read the IaC, ask only what the code and docs cannot answer, design, preview and approve, generate. Offline, never deploys." width="880">
  </picture>
</p>

1. **Read the IaC.** CloudFormation and SAM templates as they are, CDK from `cdk.out`, Terraform
   and OpenTofu from `terraform show -json` (state for an applied stack, plan for a new one),
   Terragrunt as one JSON per unit, and Kubernetes from rendered manifests (`helm template` or
   `kustomize build` output). It never parses HCL, never runs Helm or kubectl, and it asks before
   any command that needs credentials. It also reads your README, docs, runbooks, OpenAPI and SLO
   files for targets you already wrote down, and cites the file and line of each.
2. **Ask.** Questions come from what the code contains: a queue gets a staleness question, a
   database gets RTO and RPO, a cron job gets a missed-run question. Your SLIs, SLOs and SLA are
   part of it. There is no cap, and a question your docs already answer is shown with the quote
   for you to confirm.
3. **Design.** Thresholds come from your stack: Lambda duration against its timeout, RDS storage
   against its size, queue age from your answer. Existing alarms and dashboards are built on, not
   duplicated.
4. **Preview.** `preview/dashboard.html` opens in your browser, drawn as CloudWatch or Grafana.
   Want a change? Say it in chat ("make the CPU alarm a ticket") and the plugin records it.
5. **Generate.** After you approve, you get the code, the design report and offline checks of every file.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/alert-routing-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/images/alert-routing-light.svg">
    <img src="docs/images/alert-routing-light.svg" alt="Serverless example: 3 alerts page, 12 open tickets, 9 stay on the dashboard because of the alert budget of 15, and 6 more are skipped because an SLO covers them." width="880">
  </picture>
</p>

The rule is simple: symptoms page, causes ticket. A cause pages only when it's definite and imminent, such as a full
disk or no healthy targets. Alerts over the budget stay on the dashboard and the report lists
them, so nothing is silently dropped.

## Commands

| Command | What it does |
| --- | --- |
| `/gaugeloom:design [iac]` | The full run: interview, preview, code after you approve |
| `/gaugeloom:quick [iac]` | No interview, preview only; alarms that need a number wait for one |
| `/gaugeloom:review [iac]` | Audit existing monitoring: gaps, alarms that notify nobody, unwatched resources |
| `/gaugeloom:explain <alert>` | Why an alert exists, where its threshold came from, what to do when it fires |
| `/gaugeloom:proposal [out] [team\|manager\|pr]` | A one-page proposal from the design, for buy-in or a PR description |
| `/gaugeloom:example [serverless\|terraform]` | Open a bundled example and walk through it |
| `/gaugeloom:learn <edits.json>` | Apply an edits file you already have; usually you just ask in chat |
| `/gaugeloom:apply [out] [items]` | Apply the approved IaC changes and show the diff |
| `/gaugeloom:check [out]` | Re-run the offline checks |
| `/gaugeloom:help` | List the commands |

## Output

Output goes to `gaugeloom-out/` or the folder you name:

| File | Contents |
| --- | --- |
| `preview/dashboard.html` | The preview, with sample data |
| `observability-design.md` | Every alert with threshold, reason, first action and source; what was left out and why; risks found in the IaC; assumptions |
| `cloudwatch/alarms.yaml` | One CloudFormation stack: alarms, composite SLO alarms, page and ticket SNS topics, dashboard |
| `prometheus/` | `rules.yaml`, `yace.yaml`, `alertmanager.yaml` |
| `grafana/dashboard.json` | One data source variable, CloudWatch or Prometheus |
| `iac-patch/` | `changes.md` plus CloudFormation or Terraform additions that reference your resources |

Full examples: [serverless-api](skills/gaugeloom/examples/serverless-api) (nothing monitored yet)
and [three-tier-terraform](skills/gaugeloom/examples/three-tier-terraform) (an existing alarm and
log group, so it shows `iac-patch/`).

## What it is good at

- **It starts from what you deployed, so it asks less.** The inventory picks the questions. A
  queue gets a staleness question, a database gets RTO and RPO, a cron job gets a missed-run
  question, and a stack with no queues never hears about them. It won't ask what the code or
  your docs already answer.
- **Symptoms page, causes ticket.** User journeys get multiwindow SLO burn-rate alerts (14.4x and
  6x). A cause alert pages only when the problem is definite and imminent, such as a full disk or
  no healthy targets. Everything else is a ticket or a
  panel, so nobody gets woken for a warning.
- **An alert budget stops alert fatigue at design time.** The default is 15 notifying alerts.
  Lower-priority alerts move to the dashboard and are listed as "considered, not alerted". If an
  SLO already covers an alert, it's skipped and you're told why.
- **No made-up numbers.** Every threshold comes from your stack, your answers or your docs, and the
  report says which. Lambda duration is measured against its own timeout, RDS storage against its
  allocated size, a pod's autoscaler against its `maxReplicas`. Queue age comes from your staleness
  answer, replica lag from your RPO, CPU alarms from the level you said users start to feel it.
  When an answer is missing the alarm is not invented: it waits in a "waiting on you" list.
- **SLI, SLO and SLA in one place.** Each journey gets its SLI, its SLO target and window, and
  burn-rate alerts scaled to that window. An SLA is checked against the SLOs, and the error budget
  policy sets whether a burn pages or opens a ticket.
- **Metric names are verified.** A wrong name means an empty graph, so every metric, dimension set
  and statistic in the map cites the AWS page that confirms it. That check found three places where AWS's own recommended-alarms
  page lists dimensions that never receive data (DynamoDB SystemErrors, ECS Service Connect,
  SNS SMS).
- **It builds on what you have.** Existing alarms, dashboards, log groups, X-Ray, Container
  Insights, canaries and Datadog, New Relic or OpenTelemetry agents are detected and never
  duplicated. Weak spots become a numbered fix list: an alarm that notifies nobody, logs kept
  forever, missing access logs.
- **It writes into your IaC, in your style, and only after you approve.** Alarms come as
  CloudFormation or Terraform that reference your resources (`!GetAtt WebAlb.LoadBalancerFullName`,
  `aws_lb.web.arn_suffix`) and follow your repo's naming pattern. The only trace of the tool is
  a `MadeUsing = gaugeloom` tag.
- **You see it before you deploy it.** A self-contained preview, drawn like CloudWatch or Grafana,
  shows every panel and where each alert fires. Ask in chat to change a threshold, a severity or
  turn an alert off, and the plugin records the change and redraws the design.
- **Four outputs, one design.** CloudWatch, Prometheus with YACE, Grafana and the IaC patch can't
  disagree with each other.
- **No account access.** It works from files. You can run it on any repo without credentials.

### How it compares

Other tools add alarms to a stack at deploy time, or give you per-service presets. They do that
job well. This plugin works one step earlier, at design time. It reads Terraform, OpenTofu,
Terragrunt, CloudFormation and CDK, asks about your users and your on-call, and puts SLO alerts
first under a budget. It also builds on the monitoring you already have, and writes CloudWatch,
Prometheus and Grafana from one design.

## Install, update, uninstall

```
claude plugin marketplace add nubeninja/gaugeloom      # install
claude plugin install gaugeloom@gaugeloom-solo

claude plugin marketplace update gaugeloom-solo        # update
claude plugin update gaugeloom@gaugeloom-solo

claude plugin uninstall gaugeloom@gaugeloom-solo       # uninstall
claude plugin marketplace remove gaugeloom-solo        # optional
```

An update needs both commands: the first refreshes the catalog, the second updates your installed
copy. Restart Claude Code afterwards. If you installed the plugin for one project only, run the
second command in that project's folder with `--scope project`.
Inside a session, `/plugin` offers the same actions.
Install from this marketplace only, or the skill loads twice. Uninstalling
leaves your generated output folders in place.

## Run the engine yourself

The engine needs Python 3.10 or newer and PyYAML, and nothing else:

```
GL="python3 skills/gaugeloom/scripts/run.py"
$GL inventory state.json -o out/inventory.json
$GL questions out/inventory.json -o out
$GL design out/inventory.json out/answers.yaml -o out --preview
$GL design out/inventory.json out/answers.yaml -o out
$GL check out
```

## Requirements

- Claude Code, and Python 3.10 or newer with PyYAML (`python3 -m pip install pyyaml`). The skill
  asks before installing anything.
- Machine-readable IaC: a template, `cdk.out`, `terraform show -json` output, or rendered
  Kubernetes manifests.

## Limits

- One region per run. Multi-region stacks are designed region by region.
- Thresholds come from your IaC, your answers and your docs, not from your metric history. An
  alarm that needs a number nobody gave waits in the "waiting on you" list instead of guessing.
- Kubernetes on EKS is covered through Container Insights alarms from rendered manifests; without
  the Container Insights add-on CloudWatch has no node or pod metrics, so those alarms are skipped.
- Resources not yet covered: ElastiCache, Kinesis Data Streams, CloudFront.
- It never deploys or runs `apply`, asks before `terraform plan` or `cdk synth`, and never commits.

## Roadmap and feature requests

Next up are real-tool test fixtures and a published eval, thresholds from a metric export,
Application Signals SLOs and more resource types. After that come a CI drift check and a
multi-region view. Details are in [docs/ROADMAP.md](docs/ROADMAP.md).

To request a feature or report a wrong metric, [open an issue](https://github.com/nubeninja/gaugeloom/issues/new/choose)
and pick a template. Add a 👍 to an existing issue to vote for it. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Security and releases

See [SECURITY.md](SECURITY.md) to report a vulnerability and [docs/RELEASING.md](docs/RELEASING.md)
for how tagged releases are built and published. Changes are in the [CHANGELOG](CHANGELOG.md).

## License

Licensed under Apache-2.0. See [LICENSE](LICENSE).
