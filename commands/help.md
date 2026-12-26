---
description: List the gaugeloom commands and how a run works
allowed-tools: Read
---

Show this, then answer any question about it in plain language:

gaugeloom reads AWS infrastructure as code (CloudFormation, CDK, SAM, Terraform, OpenTofu, Terragrunt)
and rendered Kubernetes manifests, asks only what the code cannot tell it, and designs a budgeted alert set, dashboards and SLOs for
CloudWatch, Prometheus with YACE, and Grafana. It never calls AWS and never deploys.

| Command | What it does |
|---|---|
| `/gaugeloom:design [iac]` | Full run: interview, preview, code after approval |
| `/gaugeloom:quick [iac]` | No interview, preview only; alarms that need a number wait |
| `/gaugeloom:review [iac]` | Audit existing monitoring: gaps, broken alarms, risks |
| `/gaugeloom:explain <alert>` | Why an alert exists and how its threshold was chosen |
| `/gaugeloom:proposal [out] [audience]` | One-page proposal for a team, manager or PR |
| `/gaugeloom:example [serverless\|terraform]` | Open a bundled example and walk through it |
| `/gaugeloom:learn <edits.json>` | Apply an edits file you already have (or just ask in chat) |
| `/gaugeloom:apply [out] [items]` | Apply approved IaC changes, then show the diff |
| `/gaugeloom:check [out]` | Re-run the offline checks |
| `/gaugeloom:help` | This list |

A plain request such as "what should we monitor in this Terraform stack?" starts the same workflow
as `/gaugeloom:design`. Report bugs and request features at https://github.com/nubeninja/gaugeloom/issues.
