---
description: Explain one alert, metric or threshold from a gaugeloom design - why it exists, how the number was chosen, what to do when it fires
argument-hint: "<alert title, metric name or resource> [output folder]"
---

Explain from the gaugeloom design: $ARGUMENTS

1. Find the output folder (the one named in the arguments, else `gaugeloom-out/`, else the most recent
   folder holding a `design.json`). If none exists, say so and offer `/gaugeloom:quick`.
2. Look the item up in `design.json` (`alerts`, `dropped_for_budget`, `skipped`, `tier2`, `dashboards`)
   and in `metrics-and-alerts.md`. Match loosely on title, metric or resource name; if several match,
   list them and ask which.
3. Answer in plain language, from those files only:
   - what it measures (namespace, metric, statistic, dimensions) and why that signal matters here
   - where the threshold came from (`threshold_source` and `threshold_why`: an IaC value such as a
     timeout or allocated storage, an interview answer, a confirmed document value, or a definition)
   - why it pages, tickets, sits on the dashboard only, or was skipped (budget, covered by an SLO,
     already alarmed in the IaC)
   - the responder's first action, and its AWS documentation source from `data/metric-map.yaml`
4. If the user disagrees, offer to change it for them: tell them what you would change, and on a yes
   apply it as the skill's `references/review.md` ("Changing an alert") describes, or change the answer
   that drives it. Never edit generated files by hand.
