---
description: Turn a gaugeloom design into a one-page proposal for your team, manager or pull request
argument-hint: "[output folder] [audience: team | manager | pr]"
---

Write a proposal from the gaugeloom design for: $ARGUMENTS

1. Find the output folder (named in the arguments, else `gaugeloom-out/`). It must hold `design.json`
   and `observability-design.md`; if not, offer `/gaugeloom:quick` or `/gaugeloom:design` first.
2. Write `<output folder>/proposal.md`, at most one page, for the audience given (default: team).
   Every number and name comes from `design.json`; invent nothing and add no metric that is not there.
   - **Why**: the current state in two or three lines (existing alarms, gaps from `today` in
     `coverage.monitored`, top `risks`).
   - **What changes**: alerts by severity (page, ticket), journeys and their SLO targets, dashboards,
     and the alert budget with what it held back.
   - **Cost**: CloudWatch alarm and dashboard counts, and each Tier 2 custom metric with its cost
     flag; say that Tier 2 metrics are off until accepted. Do not estimate dollar amounts.
   - **Who is affected**: on-call answer, where pages and tickets go.
   - **Rollout**: preview reviewed, deploy the stack or apply `iac-patch/` in a non-production
     environment first, the alarms still waiting on an answer, parameters to fill.
   - **Decisions needed**: the open items (alarms waiting on an answer, assumed routing choices, parameters, Tier 2 metrics to accept).
   - For `pr`: format it as a pull request description with a short checklist.
   - For `manager`: lead with risk reduced and on-call load, keep metric names out of the first half.
3. Show the file path and the first lines. Do not open a pull request or send anything.
