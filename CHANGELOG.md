# Changelog

All notable changes to gaugeloom are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). Each release tag `vX.Y.Z` publishes the matching
section below as its GitHub release notes; see [docs/RELEASING.md](docs/RELEASING.md).

## [Unreleased]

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
