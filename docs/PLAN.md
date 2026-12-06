# gaugeloom plan (v0.1)

Source: the project handoff written on 2026-12-06. Targets are proposals; revisit them after the
first eval run.

## Why this project

- Parth's two goals: show AI-assistive skills, and make an impact in the DevOps, cloud and
  platform engineering community.
- The build must be small enough to finish and light enough to maintain.
- Chosen from five researched candidates (unchecked AI Terraform runs, drift, EU DORA evidence,
  alert fatigue, EKS upgrades). It answers alert fatigue at design time.
- Dropped: Blastmap, a hook blocking destructive `terraform apply`. Too small, crowded space, and
  a plan-only IAM role is the real control. It stays a possible interview demo.

## Decisions (Parth, 2026-12-06)

- Inputs: CloudFormation, CDK, Terraform, OpenTofu.
- Outputs: Prometheus setup, Grafana dashboard, CloudWatch dashboard.
- Metrics: CloudWatch default metrics, plus suggested custom metrics that matter; dashboards are
  designed from both.
- Name: gaugeloom, repo under pmewada-nubeninja.

## Metric rules

Tier 1 is a default CloudWatch metric (no extra cost). Tier 2 is a suggested custom metric the
user must accept. Starter set for the YAML map; verify each entry against AWS docs.

| Resource | Tier 1: default CloudWatch | Tier 2: suggested custom | Why Tier 2 |
|---|---|---|---|
| RDS | CPUUtilization, DatabaseConnections, FreeStorageSpace, FreeableMemory, ReadLatency, WriteLatency, ReplicaLag | Slow-query count (log metric filter), connection-pool saturation | Defaults show the database, not how the app uses it |
| ALB | HTTPCode_Target_5XX_Count, TargetResponseTime, UnHealthyHostCount, RequestCount | Per-route error rate and latency (EMF) | One slow route hides inside the average |
| Lambda | Errors, Throttles, Duration, ConcurrentExecutions, Invocations | Cold-start count, business outcome counts (EMF) | Invocation success is not job success |
| SQS | ApproximateAgeOfOldestMessage, ApproximateNumberOfMessagesVisible | Backlog per consumer | A deep queue with many consumers is fine |
| DynamoDB | ThrottledRequests, SystemErrors, SuccessfulRequestLatency, ConsumedRead/WriteCapacityUnits | App-side retry rate | Retries hide throttling from the caller |
| EC2 | CPUUtilization, StatusCheckFailed, NetworkIn, NetworkOut | Memory and disk used percent (CloudWatch agent) | Memory and disk are not default metrics |
| ECS | CPUUtilization, MemoryUtilization (per service) | Task restarts and running count (Container Insights) | Defaults miss crash loops |
| API Gateway | 4XXError, 5XXError, Latency, IntegrationLatency, Count | Per-route SLO from access logs | Stage-level numbers hide one failing route |

Rules: Tier 1 by default; Tier 2 states name, emit method, cost flag, reason; Tier 2 never alerts
until accepted; low-signal resources (EKS) get a short Tier 2 list and an honest note; every
alert names a responder action; alert budget about 15 per stack; journeys and SLOs on the top
row. YACE metric names follow `aws_<service>_<metric>_<statistic>`; confirm in generator tests.

## Dynamic discovery questions

The interview is built from the inventory, not fixed. Core questions (business impact, user
journeys, on-call, tooling) are always asked; resource and application questions appear only when
the stack contains something that makes them relevant; follow-ups appear only when an answer
unlocks them. Round 1 has at most 10 questions, each with a default and a reason. Selection is
deterministic code over inventory facts, so the same inputs give the same questions.

Optional app hints (an OpenAPI file or README) sharpen the defaults for journeys and
dependencies; they are never required.

Design, layers, rules and sources: [QUESTIONS.md](QUESTIONS.md). Starter bank:
[skills/gaugeloom/data/question-bank.yaml](../skills/gaugeloom/data/question-bank.yaml).

## Outputs

| Output | Files | Depends on | Offline check |
|---|---|---|---|
| CloudWatch | `cloudwatch/dashboard.json`, `cloudwatch/alarms.yaml` | AWS namespaces + custom namespace for accepted Tier 2 | JSON schema; metric names vs Tier 1 map |
| Prometheus | `prometheus/rules.yaml`, `prometheus/yace.yaml` | YACE or cloudwatch_exporter | `promtool check rules` |
| Grafana | `grafana/dashboard.json` (one data source, chosen from the tooling answer) | CloudWatch or Prometheus | JSON loads; every panel's metric exists in the source |
| Design report | `observability-design.md` | Interview answers | Every alert has a reason and an action |

The YACE config must include the custom namespace for accepted Tier 2 metrics; confirm the pinned
YACE version supports it.

## Eval and definition of done

| Check | How | Target |
|---|---|---|
| Inventory parity | Same architecture in 4 formats gives an identical inventory | 100% on 3 architectures |
| Output validity | promtool passes; Grafana and CloudWatch JSON pass schema | 100% |
| Tier 1 coverage | Supported resources with at least one Tier 1 metric | 95%+ |
| Alert budget | No stack over budget (default 15) | 100% |
| Alert quality | Every alert has reason + action | 100% |
| Question quality | No question the inventory already answers; round 1 at most 10; every question has a declared output change; question set snapshot-tested per fixture; changing an answer changes the output as declared | 100% |
| Baseline | Same stack and answers to Claude without the skill; blind score on coverage, noise, correctness | Skill ahead on 2 of 3 |

Reference architectures (x4 formats = 12 fixtures): serverless API (API Gateway, Lambda,
DynamoDB, SQS); three-tier (ALB, ECS or EC2, RDS); ClinicHub (Parth's serverless clinic app).

Done when: end to end on all 12 fixtures; eval table in README; before/after Grafana view in
README; demo GIF (dynamic interview, then dashboard); `v0.1` tag.

## Risks

| Risk | Mitigation |
|---|---|
| Crowded space (Grafana/Datadog AI, platform-skills observability skill) | Prior-art scan first; keep the edge: IaC-driven, interview-led, output as code, reason for every alert |
| A skill that is only prompts | Deterministic inventory script, reviewed metric map, published eval |
| Scope creep | AWS only, four formats through two readers |
| Messy real IaC (modules, count, for_each, CDK tokens) | Read plan JSON and synthesized templates; flag unresolved values |
| Wrong metric names | Verify against AWS docs; offline checks on all outputs |
| Custom metric cost | Cost flag on each, off by default, tied to the budget answer |
| Exporter naming drift | Generator tests pinned to one YACE version |

Prior art to check: awesome-prometheus-alerts, Sloth and OpenSLO, CloudWatch automatic
dashboards, Grafana and Datadog AI assistants, the platform-skills observability skill.

## Task list (in order)

- [x] 1. Prior-art scan (2026-12-06). No close match. Nearest: cdk-monitoring-constructs (CDK
      code, CloudWatch only, no interview), CloudWatch recommended alarms (per namespace, no
      journeys or budget), and prompt-level observability skills that take a service description,
      not IaC. One-line differentiator: still open, for Parth.
- [x] 2. Inventory schema (`skills/gaugeloom/references/inventory-schema.md`)
- [x] 3. Terraform/OpenTofu reader from plan JSON
- [x] 4. CloudFormation reader and the `cdk synth` path
- [x] 5. Parity test: four formats, one inventory (2 architectures so far; ClinicHub still to add)
- [x] 6. Metric map, verified against AWS docs (13 kinds; three conflicts in AWS's own
      recommended-alarms page recorded as `verified_note`)
- [x] 7. Facts, question selector and designer (SLO burn-rate, budget, severity policy, Tier 2)
- [x] 7b. App-hints reader (OpenAPI, README)
- [x] 8. CloudWatch, Prometheus with YACE, and Grafana generators, plus design report and offline checks
- [ ] 8b. Replace generated plan and CDK fixtures with real `terraform show -json` and `cdk synth`
      output; run `promtool` and `cfn-lint` in CI; confirm YACE metric names on one real scrape
- [ ] 9. Eval harness and baseline comparison (same stack without the skill, blind score)
- [ ] 10. README eval table, before/after Grafana view, demo GIF, `v0.1` tag
