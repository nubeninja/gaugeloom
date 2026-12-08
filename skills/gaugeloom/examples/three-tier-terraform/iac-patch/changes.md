# Proposed changes to your IaC: prod

**Nothing has been applied.** Approve each item, or the whole list, and only the approved ones are written to your IaC files.

## At a glance

- **Added** (item 1): 17 alarms, 2 SNS topics and 1 dashboard, all new. Nothing existing is changed by this item.
- **Modified** (items 2.1 to 2.3): 3 changes to resources you already have. Each lists the attribute, what it is now and what it becomes.
- Every new resource that supports tags carries `MadeUsing = gaugeloom`. No generated name, label or identifier contains the tool's name.

## How the new code follows your IaC

- Found: 6 of 6 resource names start with `prod-`.
- Found: resources repeat the same literal tags: Environment, Team.
- New names use your pattern: `prod-alerts-page`, `prod-alerts-ticket`, `prod-overview` (prefix `prod`, separator `-`).
- Tags: your common tags are repeated as literals, plus `MadeUsing`. Replace them with your tags local if you have one.
- Resource labels are `observability_*` (none of your resources use that word).

## 1. Added

Copy `observability.tf` and `observability-dashboard.json.tftpl` into the module that defines the resources (use the file layout your module already has: variables with your variables, outputs with your outputs). Run `terraform plan` (or `tofu plan`) yourself and read it before applying.

| What | Name in AWS | In your IaC | Why |
|---|---|---|---|
| SNS topic | `prod-alerts-page` | `aws_sns_topic.observability_page` | Where urgent alerts go. Subscribe your pager here. |
| SNS topic | `prod-alerts-ticket` | `aws_sns_topic.observability_ticket` | Where non-urgent alerts go. Subscribe your ticket queue or chat here. |
| SNS subscription | `(optional email)` | `aws_sns_topic_subscription.observability_email` | Only created when an alert email is set. |
| CloudWatch dashboard | `prod-overview` | `aws_cloudwatch_dashboard.observability` | The graphs the designed alerts watch. Dashboards cannot be tagged in Terraform. |

The 13 alerts (17 CloudWatch alarms: each SLO burn-rate alert is a composite alarm plus two child alarms):

| Alert | Severity | Resource | Threshold |
|---|---|---|---|
| prod-db: storage running out | page | prod-db | 42949672960 |
| prod-web: no running tasks | page | prod-web | 1 |
| Browse and buy: error budget burning 13.44x too fast | page | prod-web-alb | 1.344 |
| Browse and buy: p99 latency above 800 ms | page | prod-web-alb | 0.8 |
| prod-web-tg: no healthy targets | page | prod-web-tg | 1 |
| prod-db: read latency high | ticket | prod-db | 0.02 |
| prod-web: CPU saturated | ticket | prod-web | 75 |
| prod-web: memory saturated | ticket | prod-web | 85 |
| prod-web-alb: connections rejected | ticket | prod-web-alb | 0 |
| Browse and buy: error budget burning 5.6x too fast | ticket | prod-web-alb | 0.56 |
| prod-web-alerts: failed deliveries not reaching the dead-letter queue | ticket | prod-web-alerts | 0 |
| prod-web-alerts: notifications failing | ticket | prod-web-alerts | 0 |
| prod-web-tg: unhealthy targets | ticket | prod-web-tg | 1 |

## 2. Modified

### 2.1 Alarm prod-db-cpu notifies nobody (recommended)

| Resource | Attribute | Now | After |
|---|---|---|---|
| `aws_cloudwatch_metric_alarm.db_cpu` | `alarm_actions, ok_actions` | none (no action on any state change) | the ticket topic |

**Why:** It has no alarm actions, so it changes state in the console and nobody hears about it. You already have the topic prod-web-alerts; you can point it there instead.

```hcl
# in aws_cloudwatch_metric_alarm.db_cpu
alarm_actions = [aws_sns_topic.observability_ticket.arn]
ok_actions    = [aws_sns_topic.observability_ticket.arn]
```

### 2.2 Log group /ecs/prod-web keeps logs forever (recommended)

| Resource | Attribute | Now | After |
|---|---|---|---|
| `aws_cloudwatch_log_group.web` | `retention_in_days` | not set (logs are kept forever) | 30 days |

**Why:** No retention is set, so storage grows without limit. 30 days is a common default; raise it if an audit rule needs longer.

```hcl
# in aws_cloudwatch_log_group.web
retention_in_days = 30
```

### 2.3 prod-cluster: Container Insights is off (optional)

| Resource | Attribute | Now | After |
|---|---|---|---|
| `aws_ecs_cluster.main` | `setting containerInsights` | off | enabled (billed as custom metrics) |

**Why:** Task-level CPU, memory and running-task counts need it (the Tier 2 task-count suggestion relies on it). It is billed as custom metrics.

```hcl
# in aws_ecs_cluster.main
setting {
  name  = "containerInsights"
  value = "enabled"
}
```

## Not changed

- Every existing alarm, topic, log group and dashboard not listed under 2.
- Anything that needs an apply or deploy: this list only edits files.

## How to approve

Reply with the item numbers to apply (for example `1, 2.1, 2.3`), `all`, or `none`. Claude edits your files only for the approved items and shows the diff.
