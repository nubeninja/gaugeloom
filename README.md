<p align="center">
  <img src="assets/gaugeloom-logo.png" alt="gaugeloom logo" width="140">
</p>

<h1 align="center">gaugeloom</h1>

<p align="center">
  <b>AWS observability designed from your infrastructure as code.</b><br>
  A Claude Code plugin that reads CloudFormation, CDK, Terraform, OpenTofu or Terragrunt, asks only
  what the code cannot tell it, and writes a budgeted set of SLO alerts, dashboards and metrics,
  with a reason and a first action for every alert.
</p>

<p align="center">
  <a href="https://github.com/nubeninja/gaugeloom/actions/workflows/test.yml"><img alt="CI" src="https://github.com/nubeninja/gaugeloom/actions/workflows/test.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/nubeninja/gaugeloom/actions/workflows/security.yml"><img alt="Security" src="https://github.com/nubeninja/gaugeloom/actions/workflows/security.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License: Apache 2.0" src="https://img.shields.io/badge/license-Apache%202.0-blue"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-d97757">
</p>
<!-- After the repo is public and the first tag is released, add:
  <a href="https://github.com/nubeninja/gaugeloom/releases"><img alt="Release" src="https://img.shields.io/github/v/release/nubeninja/gaugeloom?include_prereleases&sort=semver"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/nubeninja/gaugeloom"><img alt="OpenSSF Scorecard" src="https://api.scorecard.dev/projects/github.com/nubeninja/gaugeloom/badge"></a>
-->

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#use-it">Use it</a> ·
  <a href="#slash-commands">Commands</a> ·
  <a href="#what-it-is-good-at">Strengths</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="#request-a-feature-or-report-a-bug">Request a feature</a>
</p>

![How gaugeloom works: your IaC, inventory, interview, design and preview, outputs](assets/how-it-works.webp)

## Status

**Beta, v0.1.x.** The engine runs end to end, 88+ tests pass on every supported Python, and it has
been run on two real-world Terraform stacks (a clinic platform and a public three-tier AWS sample)
with good results. What is still open before 1.0 is listed honestly in the
[roadmap](docs/ROADMAP.md#known-gaps-today): one region per run, thresholds from IaC and answers
rather than your metric history, and no drift check yet.

| Area | Supported today |
|---|---|
| IaC input | CloudFormation (YAML/JSON), CDK (`cdk synth`), SAM (basic), Terraform and OpenTofu (plan or state JSON), Terragrunt (one JSON per unit) |
| AWS resources | Lambda, SQS, DynamoDB, RDS and Aurora, ALB and target groups, API Gateway REST and HTTP, ECS services, EC2, EventBridge schedules, Step Functions, SNS |
| Outputs | CloudWatch alarms, composite SLO alarms and dashboard (one CloudFormation stack), Prometheus rules with YACE and Alertmanager, Grafana dashboard, IaC patch for CloudFormation and Terraform, design report, editable preview |
| Never | Calls AWS, reads your account, runs plan, apply or deploy |

## What it is good at

- **It starts from what you deployed, so it asks less.** The inventory decides the interview: a
  queue gets a staleness question, a database gets RTO and RPO, a cron job gets a missed-run
  question, and a stack without queues never hears about them. At most 10 questions, each with a
  default, and none the code already answers.
- **Symptoms page, causes ticket.** User journeys get multiwindow SLO burn-rate alerts (14.4x and
  6x). Cause alerts page only when the problem is definite and imminent, such as a full disk or no
  healthy targets. Everything else becomes a ticket or a dashboard panel.
- **An alert budget stops alert fatigue at design time.** The default is 15 notifying alerts.
  Lower-priority alerts move to the dashboard and are listed as "considered, not alerted", and
  alerts an SLO already covers are skipped with the reason.
- **Thresholds come from your stack, not a blog post.** Lambda duration against its own timeout,
  RDS storage against its allocated size, queue age from your staleness answer, replica lag from
  your RPO, outage windows from your RTO.
- **Metric names are verified.** Every metric, dimension set and statistic in the map cites the
  AWS page that confirms it. The check found three places where AWS's own recommended-alarms page
  lists dimensions that never receive data (DynamoDB SystemErrors, ECS Service Connect, SNS SMS).
- **It builds on what you have.** Existing alarms, dashboards, log groups, X-Ray, Container
  Insights, canaries and Datadog, New Relic or OpenTelemetry agents are detected and never
  duplicated. Weak spots become a numbered fix list: an alarm that notifies nobody, logs kept
  forever, missing access logs.
- **It writes into your IaC, in your style, only with approval.** Alarms come as CloudFormation or
  Terraform that reference your resources (`!GetAtt WebAlb.LoadBalancerFullName`,
  `aws_lb.web.arn_suffix`), named after your repo's own naming pattern. The only mark of the tool
  is a `MadeUsing = gaugeloom` tag.
- **You see it before you deploy it.** A self-contained preview in the look of CloudWatch or
  Grafana shows every panel and where each alert fires. Edit thresholds, severities or on/off in
  the page, and gaugeloom learns the edits.
- **Four backends from one design.** CloudWatch, Prometheus with YACE, Grafana, and an IaC patch,
  all from the same reviewed design, so they never disagree.
- **No account access needed.** It works from files, which makes it safe to run on any repo,
  in any environment, by anyone.

How it compares: the closest tool, [SLIC Watch](https://github.com/fourTheorem/slic-watch), adds
alarms and dashboards to CloudFormation, SAM, CDK and Serverless Framework stacks at deploy time.
gaugeloom also reads Terraform, OpenTofu and Terragrunt, interviews you, designs SLO alerts first
under a budget, builds on existing observability, and writes Prometheus and Grafana too.
[cdk-monitoring-constructs](https://github.com/cdklabs/cdk-monitoring-constructs) is CDK code
for CloudWatch only. CloudWatch recommended alarms are per service, with no journeys or budget.

## Install

Requirements: [Claude Code](https://code.claude.com/docs), and Python 3.10+ with PyYAML on the
machine (`python3 -m pip install pyyaml`). The skill asks before installing anything.

In Claude Code:

```
/plugin marketplace add nubeninja/gaugeloom
/plugin install gaugeloom@gaugeloom-solo
```

Or from a terminal:

```bash
claude plugin marketplace add nubeninja/gaugeloom
claude plugin install gaugeloom@gaugeloom-solo
```

Install from this repository's marketplace or from armory, not both, or the skill loads twice.

### Update

```bash
claude plugin marketplace update gaugeloom-solo     # fetch the latest release
claude plugin update gaugeloom@gaugeloom-solo       # move the installed plugin to it
```

In a session, run `/plugin marketplace update gaugeloom-solo`, then `/reload-plugins`. Third-party
marketplaces do not auto-update unless you turn it on for `gaugeloom-solo` in `/plugin`
(Marketplaces tab). Release notes are on the [releases page](https://github.com/nubeninja/gaugeloom/releases).

### Uninstall

```bash
claude plugin uninstall gaugeloom@gaugeloom-solo     # remove the plugin
claude plugin marketplace remove gaugeloom-solo      # optional: remove the marketplace too
```

Or open `/plugin`, Installed tab, and uninstall from there. Removing the marketplace also
uninstalls its plugins. Generated output folders in your repos are yours and are left in place.

## Use it

Ask in plain language inside a repo with IaC:

> *Design alerts and dashboards for this Terraform stack.*<br>
> *What should we monitor in our CDK app?*<br>
> *Give me SLO alerts for our API.*

Or use a slash command. A full run goes like this:

1. **Questions that need no IaC** (downtime cost, on-call, where alerts go), asked with a picker.
2. **The IaC file.** CloudFormation is read as is. For CDK run `npx cdk synth`. For Terraform or
   OpenTofu, an applied stack needs only `terraform show -json > state.json` (no plan, no provider
   calls); a new one needs a plan JSON. gaugeloom never parses HCL and asks before any command that
   needs credentials.
3. **Discovery.** What it found, what is already monitored, what it cannot watch yet, and a
   suggested dashboard home with the reason.
4. **The rest of the interview**, at most 10 questions in total.
5. **Preview.** `preview/dashboard.html` opens in your browser. Edit it, export your edits, and
   gaugeloom learns them. No code is written until you approve.
6. **Code.** CloudWatch stack, Prometheus and Grafana files, the design report, and an IaC patch
   when you chose to integrate with your existing IaC. Apply only the items you approve.

## Slash commands

| Command | What it does | When to use it |
|---|---|---|
| `/gaugeloom:design [iac]` | The full run: interview, preview, code after approval | You want the real design |
| `/gaugeloom:quick [iac]` | Defaults, no interview, preview only | A first look in two minutes |
| `/gaugeloom:review [iac]` | Audits existing monitoring: gaps, alarms that notify nobody, unwatched resources, IaC risks | Before a design, or for an audit |
| `/gaugeloom:explain <alert>` | Why an alert exists, where its threshold came from, what to do when it fires | Questions from on-call or reviewers |
| `/gaugeloom:proposal [out] [team\|manager\|pr]` | A one-page proposal from the design, numbers only from the engine | Getting buy-in, or a PR description |
| `/gaugeloom:example [serverless\|terraform]` | Opens a bundled example preview and walks through it | Seeing the output before running it |
| `/gaugeloom:learn <edits.json>` | Applies edits exported from the preview, optionally to every similar alert | After reviewing the preview |
| `/gaugeloom:apply [out] [items]` | Applies approved items from `iac-patch/` to your IaC and shows the diff | After approving the fixes |
| `/gaugeloom:check [out]` | Re-runs the offline checks | After any change to the output |
| `/gaugeloom:help` | Lists the commands | |

## What you get

For the serverless reference stack (API Gateway, 4 Lambda functions, SQS with a DLQ, DynamoDB, a
nightly schedule), [examples/serverless-api](skills/gaugeloom/examples/serverless-api) holds:

| File | Contents |
|---|---|
| `observability-design.md` | 15 alerts (3 page, 12 ticket), each with threshold, reason, first action and source; 4 more held back by the budget; Tier 2 suggestions; IaC risks |
| `cloudwatch/alarms.yaml` | One deployable CloudFormation stack: alarms, composite SLO alarms, page and ticket SNS topics, dashboard |
| `prometheus/` | Rules over YACE metrics, exporter config, Alertmanager routing by severity |
| `grafana/dashboard.json` | SLO row first, then golden signals per resource |
| `preview/dashboard.html`, `metrics-and-alerts.md` | The editable visual preview and a plain-language catalog of every metric and alert |

[examples/three-tier-terraform](skills/gaugeloom/examples/three-tier-terraform) runs on a
Terraform plan that already has an alarm and a log group, and adds `iac-patch/`: HCL alarms that
reference the plan's resources, plus the fixes to approve.

### Run the engine without Claude

```bash
GL="python3 skills/gaugeloom/scripts/run.py"
terraform show -json > state.json                     # or a plan JSON, or: npx cdk synth
$GL inventory state.json -o out/inventory.json
$GL questions out/inventory.json -o out               # questions.yaml and an answers.yaml template
$GL design out/inventory.json out/answers.yaml -o out --preview   # review preview/dashboard.html
$GL design out/inventory.json out/answers.yaml -o out             # after approval: the code
$GL check out
```

## Security and privacy

gaugeloom runs locally. It reads files and writes files, makes no network calls, and never calls
AWS. Terraform state can contain secrets, so the skill writes state JSON to a scratch folder,
and the project settings deny reading `*.tfstate`. README and OpenAPI text is treated as data,
never as instructions. Report vulnerabilities privately: see [SECURITY.md](SECURITY.md).

## Roadmap

Planned next, in order (details in [docs/ROADMAP.md](docs/ROADMAP.md)):

- **v0.1.0**: real `terraform show -json` and `cdk synth` fixtures, YACE names confirmed on a real
  scrape, and a published baseline eval (with and without gaugeloom, scored blind).
- **v0.2**: thresholds calibrated from a CloudWatch metric export (still offline),
  Application Signals SLOs, ElastiCache, Kinesis, CloudFront and EKS.
- **v0.3**: a CI drift check that fails a pull request when a new resource has no alarm, and a
  multi-region view.
- **Later**: CDK constructs output, Datadog, Pulumi and Bicep, then Azure and GCP.

Releases follow semantic versioning from git tags; see [docs/RELEASING.md](docs/RELEASING.md) and
the [CHANGELOG](CHANGELOG.md).

## Request a feature or report a bug

- **Feature or improvement**: [open an issue](https://github.com/nubeninja/gaugeloom/issues/new/choose)
  and pick *Feature request*, *Improve an existing feature*, or *New resource type or input format*.
  If a matching issue exists, add a 👍: that is how demand is counted.
- **Ideas and questions**: [Discussions](https://github.com/nubeninja/gaugeloom/discussions).
- **Bug or wrong metric**: the *Bug report* template. A wrong metric name gives a silently empty
  dashboard, so these are fixed first. Include the AWS documentation link if you have one.
- **Security issue**: privately, through [SECURITY.md](SECURITY.md).

How requests are triaged is in [CONTRIBUTING.md](CONTRIBUTING.md#request-or-suggest-a-feature).

## Contributing

Contributions are welcome, especially new resource types, metric map corrections and real IaC
samples that break something. Start with [CONTRIBUTING.md](CONTRIBUTING.md); adding a resource
type or question is described in
[skills/gaugeloom/references/extending.md](skills/gaugeloom/references/extending.md).

```bash
pip install --require-hashes -r requirements-dev.txt
python -m pytest && ruff check skills tests tools && python tools/validate_plugin.py
claude --plugin-dir .        # try your working copy in Claude Code
```

This project follows a [Code of Conduct](CODE_OF_CONDUCT.md).

## License

Apache 2.0. See [LICENSE](LICENSE).
