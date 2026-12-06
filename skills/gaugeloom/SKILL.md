---
name: gaugeloom
description: Design dashboards, alerts and metric choices for AWS infrastructure from CloudFormation, CDK, Terraform or OpenTofu code. Use when asked to design observability, alerts or dashboards for an IaC stack. (Pre-alpha, not functional yet.)
---

# gaugeloom (pre-alpha)

This skill is not functional yet. The workflow it will follow is:

1. Build an inventory from the IaC: a synthesized CloudFormation template (CloudFormation, CDK)
   or Terraform/OpenTofu plan JSON (`terraform show -json`, `tofu show -json`).
2. Derive facts from the inventory, select questions from `data/question-bank.yaml` (core,
   resource, application, governance), skip anything the inventory answers, ask at most 10 in
   one message with a default and a reason each, and save the answers as YAML.
3. Design from the inventory, the metric map and the answers: Tier 1 CloudWatch default metrics
   first, Tier 2 custom metrics only as suggestions the user must accept, about 15 alerts per stack.
4. Generate CloudWatch, Prometheus (with YACE) and Grafana outputs plus
   `observability-design.md`, and run the offline checks.

Never access a live AWS account and never apply anything. See `docs/PLAN.md` in the repository.
