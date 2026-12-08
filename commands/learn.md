---
description: Apply alert changes (severity, threshold, on/off) from an edits.json, optionally for every similar alert
argument-hint: "<edits.json> [output folder] [--generalize]"
---

Apply preview edits: $ARGUMENTS

Users normally just ask for a change in chat, and the skill writes `edits.json` itself; this command is
for a file the user already has (exported from the preview or written by hand).

1. Find `edits.json` (the path given, else the newest `edits*.json` in the output folder or the user's
   Downloads) and the output folder (named, else `gaugeloom-out/`).
2. Run `python3 "${CLAUDE_PLUGIN_ROOT}/skills/gaugeloom/scripts/run.py" learn <output folder> <edits.json>` (add `--generalize` only if the user asked for it).
3. Relay only the `worth a look:` lines it prints, each with its suggested alternative. Accept every
   other edit without comment.
4. Re-run `design ... --preview` with the same inventory and answers, and open the preview again.
