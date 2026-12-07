# Changelog

All notable changes to gaugeloom are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). Each release tag `vX.Y.Z` publishes the matching
section below as its GitHub release notes; see [docs/RELEASING.md](docs/RELEASING.md).

## [Unreleased]

### Added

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

- `all` writes the preview only, unless `--approved`.

## [0.1.0-alpha.1] - 2026-12-06

### Added

- First engine: CloudFormation, CDK (`cdk synth`), Terraform and OpenTofu plan readers giving one
  inventory; dynamic interview from a question bank; SLO burn-rate alerts, verified metric map,
  alert budget; CloudWatch, Prometheus with YACE and Grafana outputs; dashboard preview, metric
  catalog, IaC patch for CloudFormation and Terraform; offline checks.
