# Alert design

The rules the designer applies and how to explain them to SRE and platform teams.

## Principles

| Principle | Effect in gaugeloom | Source |
|---|---|---|
| Page on symptoms. Use cause alerts only for definite, imminent problems. Every page is urgent and actionable. | Journey SLO and user-facing alerts page. Cause alerts are tickets unless marked `imminent`. | Google SRE book, ch. 6 |
| Four golden signals | Dashboard panels are grouped as traffic, errors, latency, saturation. | Google SRE book, ch. 6 |
| Alert on SLO burn rate across two windows | Fast burn 14.4x (1h and 5m windows) pages. Slow burn 6x (6h and 30m windows) tickets. | Google SRE workbook, "Alerting on SLOs" |
| Base alerts on KPIs and keep non-critical alerts few; use composite alarms | Alert budget; CloudWatch burn alerts are composite alarms (long AND short) | AWS Well-Architected OPS08-BP04 |
| Detection time must fit inside the recovery objective | `rto_bound` alarms shrink their window to at most RTO/4 (minimum 5 minutes) | AWS Well-Architected REL11-BP01 |
| Thresholds depend on your situation | Values come from IaC, documents and answers. A missing number leaves the alarm waiting, listed under "Waiting on you". | CloudWatch recommended alarms |

## Burn-rate math

For an availability SLO `A` (for example 99.9), the error budget is `b = 1 - A/100`.
A burn rate `k` means errors arrive `k` times faster than the budget allows. The alert threshold
on the error ratio (%) is `k × b × 100`.

| Severity | k | Long window | Short window | Budget spent when it fires |
|---|---|---|---|---|
| page | 14.4 | 1 hour | 5 minutes | 2% of 30 days in 1 hour |
| ticket | 6 | 6 hours | 30 minutes | 5% of 30 days in 6 hours |

At 99.9% that gives 1.44% and 0.6%. The short window makes the alert reset quickly once the
problem stops.

- **CloudWatch:** two child alarms with metric math (the error metrics over the total, one
  datapoint per window) and a composite alarm `ALARM(long) AND ALARM(short)`. Only the composite
  has actions.
- **Prometheus:** `sum_over_time` ratios of YACE series for both windows, joined with `and`.
- **REST API Gateway:** `5XXError` Average is already the error ratio. For Prometheus it uses
  `5XXError` Sum over `Count` SampleCount.
- **ALB:** (`HTTPCode_Target_5XX_Count` + `HTTPCode_ELB_5XX_Count`) / `RequestCount`.

## Severity policy

1. Start from the map's severity, which assumes high criticality.
2. `downtime_cost: internal` lowers cause pages to tickets (imminent causes keep paging), and
   lowers SLO fast burn to a ticket.
3. `oncall: nobody` turns every page into a ticket. Signal classes listed in
   `digest_only.digest` (default saturation and latency) become `digest`: no notification, kept
   for a daily review.
4. `dlq_owner` and `scheduled_jobs.missed_run` set those alarms directly.
5. Resources in environments outside `environments.alert` get no alarms.

## Threshold rules (`threshold.rule` in the map)

| Rule | Value |
|---|---|
| `timeout_pct` | p90 Duration above 80% of the Lambda timeout in IaC |
| `storage_pct` | FreeStorageSpace below 10% of `AllocatedStorage` (converted to bytes) |
| `queue_staleness` | ApproximateAgeOfOldestMessage at or above the staleness answer (seconds) |
| `replica_lag_rpo` | ReplicaLag above half the RPO (at least 30 s) |
| `reserved_concurrency_pct` | ConcurrentExecutions above 90% of reserved concurrency |
| `latency_target` | the journey p99 target (ALB is scaled to seconds) |
| `error_rate_pct` | 3x the stated baseline error rate; otherwise the fast-burn rate of the journey SLO; otherwise the alarm waits on `traffic_shape` |
| `saturation` | the level from `capacity_limits` where users start to feel it; otherwise the alarm waits |
| `static` / `count` | a fixed value with the reason in the map |

## Budget and skip logic

- Order: page before ticket, symptom before cause, priority, AWS-recommended first.
- Notifying alerts beyond the budget move to "considered, not alerted" and stay on the dashboard.
- `superseded_by_slo`: an entry point's own error or latency alarms are skipped when a journey
  covers it.
- `superseded_by_caller_slo`: throttle and duration alarms on functions behind such an API are
  skipped, because users see those failures as 5xx or latency.
- Alarms that already exist in the IaC (same namespace, metric and resource) are not generated.

## AWS documentation conflicts found during verification

The CloudWatch "Recommended alarms" page disagrees with the services' own metric pages in three
places. gaugeloom follows the service pages:

1. **DynamoDB `SystemErrors`** is published only with `TableName` and `Operation`. An alarm on
   `TableName` alone stays in INSUFFICIENT_DATA. gaugeloom shows it per operation (SEARCH) on
   the dashboard.
2. **ECS `HTTPCode_Target_5XX_Count` and `TargetResponseTime`** are Service Connect metrics keyed
   by `TargetDiscoveryName`, not `ClusterName`/`ServiceName`. They are not copied.
3. **SNS SMS alarms** list wrong dimensions and statistics. Only `NumberOfNotificationsFailed` per
   topic is used.

Other traps the map handles: `UnHealthyHostCount` (capital H), ALB `TargetResponseTime` in
seconds, RDS latencies in seconds, HTTP API `5xx` vs REST `5XXError`, EventBridge `Invocations`
only sent when non-zero (absence alarms treat missing data as breaching), DLQ redrives not
counted in `NumberOfMessagesSent`, and the Step Functions metric `ExecutionThrottled` (singular).
