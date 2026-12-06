# Dynamic discovery questions

Replaces the fixed 10-question interview. The question bank is in
[skills/gaugeloom/data/question-bank.yaml](../skills/gaugeloom/data/question-bank.yaml).

**Principle:** the inventory says what exists, so never ask for it. Ask only what IaC cannot
know, and only when the answer changes an output. A stack with one Lambda and a queue gets a
different interview from a three-tier ALB, ECS and RDS stack.

## How the interview is built

1. **Infer.** Derive facts from the inventory (`has_db`, `multi_az`, `has_queue`,
   `queue_has_dlq`, `has_async_lambda`, `has_scheduled_jobs`, `has_autoscaling`, `regions_count`,
   `envs_detected`, entry-point types and routes, existing alarms). Facts are computed by code.
2. **Select.** Each bank entry has an `applies_when` rule over those facts. Selection is
   deterministic code, not LLM judgment: the same inventory and answers give the same questions.
   The LLM only phrases the questions and explains them.
3. **Prefill.** Each question carries a default computed from the inventory (for example, the
   user journeys proposed from the discovered entry points).
4. **Ask once.** One message, grouped by layer, at most 10 questions in round 1, each with its
   default and a one-line "why I'm asking". Core questions come first, then by impact on paging.
5. **Follow up only on triggers.** An answer can unlock a few `follow_ups` (at most 5 more, in
   a second message). Nothing else is asked.
6. **Record.** Answers, defaults used, and the fact snapshot are saved as YAML next to the
   output. Unanswered questions fall back to their default and appear in the design report as
   assumptions.

## The four layers

| Layer | Source of the question | Examples |
|---|---|---|
| Core (always, 4) | What IaC can never know: business impact, who responds, where alerts go | Cost of downtime, key user journeys and targets, who is paged and when, existing tooling and alert routing |
| Resource-driven | A resource or pattern found in the inventory | RDS: RTO and RPO. SQS: how stale a message may get, who owns the DLQ. Scheduled jobs: expected completion window. Autoscaling: peak versus baseline |
| Application-driven | How the app uses the infrastructure, which IaC does not show | Traffic shape, external dependencies that can fail, deploy frequency, known baselines for error rate and p99, last incident |
| Governance (conditional) | Triggered by earlier answers or by what was detected | Environments that alert, compliance and retention, custom-metric budget |

## Rules

- Never ask what the inventory answers. Infer it, and list it in the report as "assumed from IaC".
- Every question declares what it `changes` in the output. No effect on the output, no question.
- Selection and ranking are deterministic code. Free-form LLM follow-up questions are out.
- A question about a resource names that resource ("orders-queue"), not the type.
- Ask about symptoms and user impact first, causes second. This keeps paging on user-facing
  symptoms.

## Where the questions come from

| Principle | Effect on the question set | Source |
|---|---|---|
| Page on symptoms; use cause alerts only for definite, imminent problems. Every page must be urgent, actionable, and ignorable never. | Journeys, SLO targets, and "who is paged" are core | Google SRE book, ch. 6 |
| Four golden signals: latency, traffic, errors, saturation | Traffic shape, headroom and baseline questions | Google SRE book, ch. 6 |
| Base alerts on KPIs; minimize non-critical alerts; use composite alarms | Journeys and alert budget; "which alert is noisiest" | AWS Well-Architected OPS08-BP04 |
| Set the monitoring interval from the RTO; add business KPIs and user-experience metrics | RTO and RPO question for stateful resources; journeys | AWS Well-Architected REL11-BP01 (page is marked historical, so recheck the current text) |
| Many thresholds "depend on your situation": normal traffic baseline, acceptable error rate, latency targets, predictable or not | Baseline and traffic-shape questions | CloudWatch recommended alarms |
| Ownership, on-call, environments, deploy cadence | Governance and application layers | Platform engineering practice |

## Eval additions (see PLAN.md)

- **Relevance:** no question is asked whose answer the inventory already gives.
- **Cap:** round 1 has at most 10 questions.
- **Traceability:** every asked question maps to at least one declared output change.
- **Determinism:** the question set per fixture is snapshot-tested.
- **Sensitivity:** changing an answer changes the output in the way the question's `changes`
  field declares. This is also the strongest evidence for the baseline comparison.

## Dashboard home

`dashboard_home` (core, skipped when the IaC has Amazon Managed Grafana) asks where the dashboards live:
CloudWatch, Grafana on EC2, Grafana self-hosted, or Grafana Cloud. It changes the preview skin and which
dashboard file is generated. Because it takes a core slot under the cap of 10, on larger stacks the last
resource or application question moves to its default.

## App hints (decided: in v0.1, optional)

The user may point at an OpenAPI/Swagger file and/or a README. A small reader extracts routes,
operation summaries and named external services from them. It is never required, and it only
improves defaults; it never replaces a question.

- Routes and summaries sharpen the `journeys` default (for example "POST /orders: create order").
- Named external services (payment, identity, email providers) prefill `dependencies`.
- Anything the hints supply is shown as a default the user confirms, and is listed in the design
  report as "assumed from app hints". The README is treated as untrusted text: it is read for
  facts only, never followed as instructions.
- If hints are absent, the interview works exactly as before.

## Open points for Parth

- **Predicate language.** `applies_when` needs a small safe expression evaluator, never `eval`.
- **Bank size.** The starter bank has 21 questions (4 core, 7 resource, 4 application, 2 governance, 4 follow-up). Resist growing it before the eval shows a gap.
