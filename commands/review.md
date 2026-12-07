---
description: Audit the monitoring already in your IaC - gaps, alarms that notify nobody, unwatched resources - without designing new alerts
argument-hint: "[path to template, cdk.out, or plan/state JSON]"
---

Review the observability that already exists in: $ARGUMENTS

The user wants an audit, not a new design. Use the engine for every fact; do not judge from memory.

1. Get the machine-readable IaC as SKILL.md step 1 says. With `GL=python3 "${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/scripts/run.py"` and
   `OUT` = `gaugeloom-review/`, run `$GL inventory <iac...> -o $OUT/inventory.json`, then
   `$GL questions $OUT/inventory.json -o $OUT` and
   `$GL design $OUT/inventory.json $OUT/answers.yaml -o $OUT --preview` (defaults; preview files only).
2. Report from `$OUT/design.json` and `$OUT/observability-design.md`, in this order:
   - **What is there**: `existing` alarms, dashboards, log groups and signals (X-Ray, Container Insights,
     canaries, vendor agents), in a few lines.
   - **Gaps**: resources in `coverage` that nothing watches, with the reason; journeys with no SLO.
   - **Fixes to what exists**: every item in `improvements` (alarm with no action, log group with no
     retention, missing access logs, tracing off), each with its exact change.
   - **IaC risks**: `risks` (for example an async Lambda with no DLQ).
3. Rank the top 5 by impact on catching a real outage, and say why for each in one line.
4. Offer `/gaugeloom:design` to turn the gaps into a budgeted alert set, and `/gaugeloom:apply` for
   the fixes once a design exists. Change no files.
