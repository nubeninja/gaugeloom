---
description: Open a bundled example design and walk through what gaugeloom produces, no IaC needed
argument-hint: "[serverless | terraform]"
allowed-tools: Read, Bash(open:*), Bash(xdg-open:*)
---

Show the user a worked gaugeloom example: $ARGUMENTS

Examples live in `${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/examples/`:

- **serverless** (default): `serverless-api/`, API Gateway, 4 Lambda functions, SQS with a DLQ,
  DynamoDB and a nightly schedule, with nothing monitored yet.
- **terraform**: `three-tier-terraform/`, an ALB, ECS service and RDS stack from a Terraform plan that
  already has an alarm and a log group, so it shows `iac-patch/` and the improvements.

1. Open `<example>/preview/dashboard.html` for the user (`open` on macOS, `xdg-open` on Linux).
2. Walk through it in about 10 lines using `observability-design.md` and `metrics-and-alerts.md` from
   the same folder: what was read, the journeys and SLOs, why the paging alerts page and the rest ticket, one
   threshold that came from the IaC, what the budget held back, and one Tier 2 suggestion.
3. For the terraform example, also show the first section of `iac-patch/changes.md`.
4. Close with how to run it on their own stack: `/gaugeloom:quick` for a first look,
   `/gaugeloom:design` for the full interview.
