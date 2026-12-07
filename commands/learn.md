---
description: Apply the edits you exported from the preview (edits.json) and optionally learn them for every similar alert
argument-hint: "<edits.json> [output folder] [--generalize]"
---

Apply preview edits: $ARGUMENTS

1. Find `edits.json` (the path given, else the newest `edits*.json` in the user's Downloads or the
   output folder) and the output folder (named, else `gaugeloom-out/`).
2. Run `python3 "${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/scripts/run.py" learn <output folder> <edits.json>` (add `--generalize` only if the user asked for it).
3. Relay only the `worth a look:` lines it prints, each with its suggested alternative. Accept every
   other edit without comment.
4. If the user did not pass `--generalize`, ask once whether every alert on the same resource type and
   metric should follow these edits; if yes, re-run with `--generalize`.
5. Re-run `design ... --preview` with the same inventory and answers, and open the preview again.
