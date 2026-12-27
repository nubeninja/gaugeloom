# Changelog

All notable changes to gaugeloom are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). Each release tag `vX.Y.Z` publishes the matching
section below as its GitHub release notes; see [docs/RELEASING.md](docs/RELEASING.md).

## [Unreleased]

## [0.1.0-beta.7] - 2026-12-27

### Fixed

- `/gaugeloom:review` could hide unwatched resources, because `coverage` listed what the design would
  watch as if it were watched today. Each resource now says what it has now: an alarm that takes an
  action, only silent alarms, or none. Alarms that could not be tied to a resource are listed too.
- An alarm with an empty `alarm_actions` list or variable, or with its actions switched off, counted as
  notifying someone. It is now reported as silent, and the suggested fix for a switched-off alarm
  switches it on without replacing your own actions.
- Metric math alarms now count for the resources they read.
- An alarm on a target group no longer counts as an alarm on its load balancer.
- An alarm with no action of its own is no longer called silent when a composite alarm notifies for it,
  as in the SLO alarms gaugeloom generates.
- Generated CloudFormation files no longer use YAML aliases (`&id001`), which CloudFormation does not support
  according to its user guide. Repeated values are written out in full. Regenerate `alarms.yaml` to get this.

There is no 0.1.0-beta.6 release; that number was skipped because its tag was pushed too early.

## [0.1.0-beta.5] - 2026-12-26

### Fixed

- The update instructions in the README and the release notes now include
  `claude plugin update gaugeloom@gaugeloom-solo` and a restart. Refreshing the marketplace alone
  left the installed plugin on its old version.
- `questions --no-iac` no longer reports "regions: 1" or "no existing observability" when no
  infrastructure has been read. It says what is not known yet.
- The skill no longer reads `.tf` files to describe a stack or its gaps, and it stops and explains
  when the engine cannot run instead of writing its own review.
- The skill asks the engine's questions word for word, and reports every place where your documents
  disagree.

## [0.1.0-beta.4] - 2026-12-26

### Fixed

- A run started with a plain request now writes to `gaugeloom-out/`, the folder `/gaugeloom:apply`,
  `check`, `learn` and `proposal` read by default. It used `out/`, so those commands could not find it.
- `/gaugeloom:quick` and `/gaugeloom:review` create their output folder first and spell out the full
  engine command. As written before, the first step could fail.

### Changed

- `/gaugeloom:check` pre-approves only gaugeloom's own check command, not every Python command.
- `/gaugeloom:review` and `/gaugeloom:proposal` no longer mention default numbers: an unanswered
  number leaves its alarm waiting.
- Values found in your documents are confirmed as one batch in the interview's sample message too.
- `/gaugeloom:help` lists rendered Kubernetes manifests as an input.

There is no 0.1.0-beta.3 release; that number was skipped.

## [0.1.0-beta.2] - 2026-12-08

The first public beta of gaugeloom. It reads your AWS infrastructure code, asks only what the code
and your docs cannot answer, and designs the alerts, dashboards and SLOs your stack needs. It
never touches your AWS account.

### Highlights of 0.1

- **Reads your IaC as it is:** CloudFormation and SAM, CDK (`cdk.out`), Terraform and OpenTofu
  plan or state JSON, Terragrunt (one JSON per unit) and rendered Kubernetes manifests.
- **Asks only what the code can't tell it:** questions are picked from what you deployed,
  including your SLIs, SLOs, SLA and on-call. Targets already written in your README, docs,
  runbooks or OpenAPI are quoted with file and line for you to confirm.
- **No made-up numbers:** every threshold comes from your stack, your answers or your docs, and
  the report says which. An alarm missing its number waits in a "waiting on you" list.
- **Symptoms page, causes ticket:** multiwindow SLO burn-rate alerts on user journeys come first,
  under an alert budget (15 notifying alerts by default); the rest go to the dashboard with the
  reason.
- **One design, four outputs:** CloudWatch alarms and dashboard, Prometheus rules with YACE and
  Alertmanager, Grafana, and an IaC patch in your own CloudFormation or Terraform style.
- **Preview before code:** a self-contained dashboard preview and a plain-language catalog of
  every metric and alert. Ask in chat for changes; code is written only after you approve.
- **Verified metric map:** every metric, dimension set and statistic cites the AWS page that
  confirms it.
- **10 slash commands:** `design`, `quick`, `review`, `explain`, `proposal`, `example`, `learn`,
  `apply`, `check` and `help`.

### Changed

- README: the limits now match what ships (Kubernetes on EKS through Container Insights is
  covered; no "review after two weeks" thresholds), and preview changes are asked for in chat.
- `/gaugeloom:proposal` no longer mentions "review after two weeks" thresholds in the rollout.

## [0.1.0-beta.1] - 2026-12-08

### Added

- Pre-commit hooks (`.pre-commit-config.yaml`): file hygiene, ruff, gitleaks, zizmor, actionlint,
  the repo rules, the example checks and the README diagram check on commit, and the tests on
  push. CI runs them in a new `pre-commit hooks` job.

### Changed

- The marketplace now pins the plugin to its release tag (`"source": {"source": "github", "repo":
  "nubeninja/gaugeloom", "ref": "v0.1.0-beta.1"}`) instead of `./`, so installs get the tagged
  release, never an unreleased commit. `tools/release.py bump` sets the ref, the validator and
  tests enforce it, and the release workflow refuses a tag that differs from the ref or is not
  `main`'s head. `main` now always equals the latest release.

## [0.1.0-alpha.2] - 2026-12-07

### Added

- SLI, SLO and SLA in the interview: each journey's SLO target, latency percentile and window,
  the error budget policy, and the SLA, which is checked against the SLOs. Burn-rate alerts scale
  with the window, and the report has a "Service levels" section.
- `run.py evidence`: scans the repo's own documents (README, docs, ADRs, runbooks, OpenAPI, SLO
  specs, Prometheus rules, dashboards) for SLAs, SLOs and thresholds, with file, line and conflicts;
  questions it can answer are shown with the quote to confirm.
- Kubernetes: `--k8s` reads rendered manifests (Deployments, StatefulSets, DaemonSets, HPA and KEDA)
  into Container Insights alarms for unavailable replicas, crash loops, CPU and memory against the
  pod limit and the autoscaler ceiling. Helm and kubectl are never run.
- Serverless and messaging coverage: Lambda stream iterator age, async event age and DLQ errors;
  SQS messages in flight and near-retention; SNS redrive failures; EventBridge DLQ and throttling;
  EventBridge Scheduler dropped invocations; Step Functions timeouts and throttling.
- Slash commands: `/gaugeloom:design`, `quick`, `review`, `explain`, `proposal`, `example`, `learn`,
  `apply`, `check` and `help`, each driving the existing engine.
- GitHub Actions: CI on Python 3.10 to 3.14 (Linux) and macOS, ruff lint and format, plugin and
  marketplace validation with the Claude Code CLI, CodeQL, zizmor, actionlint, dependency review,
  a secret scan, OpenSSF Scorecard, Dependabot, and a tag-driven release workflow with build
  provenance.
- `tools/release.py` (version bump, tag check, release notes) and `tools/validate_plugin.py`.
- Open-source files: CONTRIBUTING, SECURITY, CODE_OF_CONDUCT, issue and pull request templates,
  release plan and roadmap.
- Terragrunt input: one plan or state JSON per unit, units listed by `run.py units`.
- Generated names, labels and descriptions follow the repo's own naming pattern; the only mark
  of the tool is the tag `MadeUsing = gaugeloom`.
- Interactive interview: picker questions, `dashboard_home` asked after discovery with an
  engine-chosen recommendation, and `questions --no-iac` for the questions that need no IaC.
- Terraform and OpenTofu state JSON reader, so an applied stack needs no plan.

### Changed

- No default thresholds. Every alarm value comes from the IaC, an answer, a cited document or a
  stated definition, and the report labels which. An alarm whose answer is missing is left out and
  listed under "Waiting on you". AWS-recommended percentages were removed.
- The interview has no question cap; follow-ups are asked until none are left.
- `scaling_headroom` became `capacity_limits` (CPU, memory, limit warning and database latency).
- `all` writes the preview only, unless `--approved`.

## [0.1.0-alpha.1] - 2026-12-06

### Added

- First engine: CloudFormation, CDK (`cdk synth`), Terraform and OpenTofu plan readers giving one
  inventory; dynamic interview from a question bank; SLO burn-rate alerts, verified metric map,
  alert budget; CloudWatch, Prometheus with YACE and Grafana outputs; dashboard preview, metric
  catalog, IaC patch for CloudFormation and Terraform; offline checks.
