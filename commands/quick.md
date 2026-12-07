---
description: Fast first look - design with default answers and show the preview, no interview
argument-hint: "[path to template, cdk.out, or plan/state JSON]"
---

Give a fast first look at monitoring for: $ARGUMENTS

This is the user explicitly asking to skip the interview and use defaults, which SKILL.md allows.

1. Find or ask for the machine-readable IaC exactly as SKILL.md step 1 says (never parse HCL).
2. Run, with `GL=python3 "${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/scripts/run.py"` and `OUT` = `gaugeloom-quick/`:
   - `$GL inventory <iac...> -o $OUT/inventory.json`
   - `$GL questions $OUT/inventory.json -o $OUT` (writes `answers.yaml` with every default)
   - `$GL design $OUT/inventory.json $OUT/answers.yaml -o $OUT --preview`
3. Open `$OUT/preview/dashboard.html` for the user (`open` on macOS, `xdg-open` on Linux).
4. Reply in at most 8 lines: alerts by severity, journeys found, the top 3 IaC risks, parameters to fill,
   and say plainly that every answer is a default listed under "Defaults used" in
   `observability-design.md`.
5. Offer `/gaugeloom:design` to replace the defaults with real answers. Do not generate code here.
