---
description: Audit the monitoring already in your IaC - gaps, alarms that notify nobody, unwatched resources - without designing new alerts
argument-hint: "[path to template, cdk.out, or plan/state JSON]"
---

Review the observability that already exists in: $ARGUMENTS

The user wants an audit, not a new design. Use the engine for every fact; do not judge from memory.

1. Get the machine-readable IaC as SKILL.md step 1 says. Then run these (`run.py` is
   shorthand for `python3 "${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/scripts/run.py" <command>`; write it
   out in full each time):
   - `mkdir -p gaugeloom-review` (the first command does not create it)
   - `run.py inventory <iac...> -o gaugeloom-review/inventory.json`
   - `run.py questions gaugeloom-review/inventory.json -o gaugeloom-review`
   - `run.py design gaugeloom-review/inventory.json gaugeloom-review/answers.yaml -o gaugeloom-review --preview`
     (preview files only; unanswered numbers stay null, so their alarms wait)
2. Report from `gaugeloom-review/design.json` and `gaugeloom-review/observability-design.md`, in this order:
   - **What is there**: `existing` alarms, dashboards, log groups and signals (X-Ray, Container Insights,
     canaries, vendor agents), in a few lines.
   - **Gaps**: read `today` on each entry of `coverage.monitored`. That list is what the design would
     watch; only `today` says what is alarmed now. Name the resources with `none` (no alarm in this
     IaC) and with `silent` (only alarms that notify nobody). `alarmed` means at least one alarm takes
     an action, not that every important metric is covered; an action that only scales tells
     nobody. Then `coverage.left_out` with its reasons, and journeys with no SLO.
     Always report `none` and `silent` as gaps. Add "check first" to a `none` resource only when an
     alarm in `coverage.unmatched_alarms` has the namespace of that resource type (an `AWS/RDS` alarm
     for a database): it could not be tied to a resource. An unrelated one (`AWS/Billing`, a log
     metric) changes nothing. If `existing` shows a composite alarm, add that a silent alarm may
     notify through it.
   - **Fixes to what exists**: every item in `improvements` (alarm with no action, log group with no
     retention, missing access logs, tracing off), each with its exact change.
   - **IaC risks**: `risks` (for example an async Lambda with no DLQ).
3. Rank the top 5 by impact on catching a real outage, and say why for each in one line.
4. Offer `/gaugeloom:design` to turn the gaps into a budgeted alert set, and `/gaugeloom:apply` for
   the fixes once a design exists. Change no files.
