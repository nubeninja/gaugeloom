# gaugeloom

An observability skill for Claude that reads your real infrastructure code, asks questions chosen from
what it found, and designs the dashboards, alerts and metrics your stack actually needs, with a
reason and a responder action behind every alert.

> **Status: pre-alpha.** Nothing is runnable yet. See [docs/PLAN.md](docs/PLAN.md) for the v0.1
> plan and task list.

## What v0.1 will do

- **Read** CloudFormation, CDK (after `cdk synth`), Terraform and OpenTofu (from plan JSON).
- **Ask** a short, dynamic set of questions (at most 10) chosen from what it found: a queue
  gets a message-age question, a database gets RTO and RPO, a scheduled job gets a missed-run
  question. It never asks what your IaC already tells it.
- **Generate**, offline and checked:
  - a CloudWatch dashboard and alarms,
  - Prometheus alert rules plus a YACE exporter config,
  - a Grafana dashboard,
  - an `observability-design.md` report explaining every alert.
- Use CloudWatch default metrics first, and suggest custom metrics (with a cost flag) only where
  defaults miss what matters.

It never touches your AWS account and never applies anything.

## Scope

AWS only for v0.1. Pulumi, Bicep, Kubernetes, Azure, GCP and Datadog are later.

## License

Apache 2.0. See [LICENSE](LICENSE).
