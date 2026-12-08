# Preview, edits and the IaC patch

Read this in step 4 before presenting the preview, and in step 5 when `iac-patch/changes.md` exists.

## The preview page

`design --preview` writes only the review files (`preview/dashboard.html`, `metrics-and-alerts.md`,
`observability-design.md`, `design.json`). The page is drawn as the tool chosen in `dashboard_home`
(CloudWatch console look, or Grafana on EC2, self-hosted or Cloud). Open it for the user (`open` on
macOS, `xdg-open` on Linux, the path the command prints) and lead the reply with it. Treat the page as
read-only: the user asks you for changes in chat. (The page has an Export edits button; do not point the
user to it. If they use it anyway, handle the file as below.)

What the page shows, top to bottom, and how to talk about it:

- **What gaugeloom read**: every resource in the plan, state or template, as counts (read, watched, read
  but not watched, unknown types, nothing to watch) and one line per resource left out with the reason.
  Use it to answer "did it read everything?": point to this panel, not to the inventory.
- **Already in your IaC**: the graphs of each CloudWatch dashboard the IaC defines. When one exists,
  present the design as additions to it plus alarms: the generated CloudWatch dashboard leaves out graphs
  that are already there (the cards say which), and the alarms still cover those metrics.
- Then journeys and SLOs, and one section per purpose (edge, load balancing, compute, data, messaging,
  network), each resource under its own heading.

## Changing an alert

When the user asks for a change in chat, find the alert's `id` in `design.json` (match loosely on title,
metric or resource; if several match, ask which) and write `OUT/edits.json`:

```json
{"alerts": {"prod-web-cpu-high": {"severity": "ticket"}, "prod-db-read-latency": {"threshold": 0.05}, "prod-web-alb-rejected-connections": {"disabled": true}}}
```

Only `threshold` (in the alert's own unit, as in `design.json`), `severity` (`page`, `ticket`, `digest`)
and `disabled` can change, so no unverified metric name can enter. Run `learn OUT OUT/edits.json`. It
merges the edit into `overrides.yaml` and prints `worth a look:` lines for the few edits that matter (an
unreachable threshold, a user-facing alert turned off, a page with nobody on call, a page threshold raised
over 3x). Relay only those lines, with the suggested alternative; accept every other edit without comment.
Add `--generalize` only when the user asks for the change on every similar alert ("all Lambda error
alarms"); do not offer it otherwise. Then re-run `design --preview` and show the page again.

A change that comes from a wrong answer (a staleness, a limit, an SLO target) belongs in `answers.yaml`,
not in an edit: fix the answer and re-run `design`.

## After approval

`design` without `--preview` (or `all --approved`) writes the code; `references/outputs.md` lists every
file and how it is deployed. A re-run stops if a generated file was edited (it records a hash of each);
pass `--force` only after the user agrees. The command ends with the offline checks. If a check fails,
stop and report the error; do not edit the metric map or the generated files to make it pass. Warnings
(alarms waiting on an answer, parameters to fill, promtool missing) go to the user. When alarms are
waiting, list them with the question each needs and offer to ask those now; a re-run with the answers
adds them.

## Reviewing `iac-patch/changes.md` (step 5)

It is the review explanation. It opens with what was added and modified in numbers, then how the new code
follows the repo (the name prefix and separator, how tags are written, which names are assumed), then
**1. Added** (every new resource with its name and tags) and **2. Modified** (each fix to what is already
there, with the attribute, what it is now and what it becomes: alarms that notify nobody, thresholds that
differ, log groups without retention, missing access logs, Container Insights, tracing), then what was
not changed.

Ask which items to apply, and apply only those, in the repo's own file layout and style. The patch files
are a proposal: put the resources where this repo keeps such things, and keep its naming and tag
expressions as written in `changes.md`. Merge the CloudFormation additions into the template, or copy the
`.tf` and `.tftpl` content into the module, and edit the named resources. CDK gets `changes.md` only,
since `cdk.out` is not the source. Show the diff afterwards.
