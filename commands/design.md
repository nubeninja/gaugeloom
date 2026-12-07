---
description: Design alerts, dashboards and SLOs for this repo's AWS IaC, with the interview and a preview before any code
argument-hint: "[path to template, cdk.out, or plan/state JSON] [-o output folder]"
---

Run the full gaugeloom workflow on: $ARGUMENTS

Use the **gaugeloom** skill and follow its SKILL.md workflow exactly, steps 0 to 6: the questions that
need no IaC first, then the machine-readable IaC, the inventory, the rest of the interview (with the
interactive picker), the preview, and code only after the user approves the preview.

- Engine: `python3 "${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/scripts/run.py"`
- If no path was given, look for the IaC in the current repo (a CloudFormation or SAM template,
  `cdk.out/`, a Terraform or OpenTofu plan or state JSON, or `terragrunt.hcl` units) and say which one you found.
  If only `.tf` files exist, ask the user for `terraform show -json` output; never parse HCL.
- Output folder: the one after `-o` in the arguments, else `gaugeloom-out/`.
- Every hard rule in SKILL.md applies: no AWS calls, no apply or deploy, no metric outside
  `data/metric-map.yaml`, no hand-written alarms.
