---
description: Re-run gaugeloom's offline checks on a generated output folder
argument-hint: "[output folder]"
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/scripts/run.py" check:*), Read
---

Run `python3 "${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/scripts/run.py" check <folder>`, where the folder is `$ARGUMENTS` or, if empty, `gaugeloom-out/`.

Report PASS or FAIL first. List every error. Group warnings into: parameters to fill before deploying,
thresholds to review, and missing tools (for example `promtool`). If a check fails, do not edit the
metric map or the generated files to make it pass: explain the failure and what input change would fix it.
