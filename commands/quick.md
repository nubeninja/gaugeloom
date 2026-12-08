---
description: Fast first look - design without the interview and show the preview
argument-hint: "[path to template, cdk.out, or plan/state JSON]"
---

Give a fast first look at monitoring for: $ARGUMENTS

This is the user explicitly asking to skip the interview, which SKILL.md allows. Numbers have no defaults, so
alarms that need an answer are left out and listed under "Waiting on you"; the rest still get designed.

1. Find or ask for the machine-readable IaC exactly as SKILL.md step 1 says (never parse HCL).
2. Run, with `GL=python3 "${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/scripts/run.py"` and `OUT` = `gaugeloom-quick/`:
   - `$GL inventory <iac...> -o $OUT/inventory.json`
   - `$GL evidence <repo> -o $OUT`, then `$GL questions $OUT/inventory.json --evidence $OUT/evidence.json -o $OUT`
     (writes `answers.yaml`: routing choices prefilled, numbers null). Fill a number only from an evidence item
     with a file and line, and record it under `_sources`.
   - `$GL design $OUT/inventory.json $OUT/answers.yaml -o $OUT --preview`
3. Open `$OUT/preview/dashboard.html` for the user (`open` on macOS, `xdg-open` on Linux).
4. Reply in at most 8 lines: alerts by severity, journeys found, the top 3 IaC risks, parameters to fill,
   how many alarms are waiting on an answer, and say plainly that the choices assumed are listed in
   `observability-design.md`.
5. Offer `/gaugeloom:design` to answer the waiting questions. Do not generate code here.
