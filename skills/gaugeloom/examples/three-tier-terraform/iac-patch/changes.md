# Proposed changes to your IaC: prod

gaugeloom proposes these changes. **Nothing has been applied.** Approve each item, or the whole list, and only the approved ones are added to tests/fixtures/three-tier/terraform.plan.json.

## What your IaC already has

- 1 CloudWatch alarm (1 notify nobody)
- 1 log group (1 keep logs forever)

## 1. Add the designed alerts

Copy `gaugeloom-observability.tf` and `gaugeloom-dashboard.json.tftpl` into the module that defines the resources. Dimensions reference your resources (`aws_lambda_function.x.function_name`), so the alarms follow renames. Run `terraform plan` (or `tofu plan`) yourself and read it before applying.

| Alert | Severity | Resource | Threshold |
|---|---|---|---|
| prod-db: storage running out | page | prod-db | 21474836480 |
| prod-web: no running tasks | page | prod-web | 1 |
| Browse and buy: error budget burning 14.4x too fast | page | prod-web-alb | 1.44 |
| Browse and buy: p99 latency above 800 ms | page | prod-web-alb | 0.8 |
| prod-web-tg: no healthy targets | page | prod-web-tg | 1 |
| prod-db: read latency high | ticket | prod-db | 0.02 |
| prod-web: CPU saturated | ticket | prod-web | 70 |
| prod-web: memory saturated | ticket | prod-web | 80 |
| prod-web-alb: connections rejected | ticket | prod-web-alb | 0 |
| Browse and buy: error budget burning 6.0x too fast | ticket | prod-web-alb | 0.6 |
| prod-web-alerts: notifications failing | ticket | prod-web-alerts | 0 |
| prod-web-tg: unhealthy targets | ticket | prod-web-tg | 1 |

## 2. Fix what is already there

### 2.1 Alarm prod-db-cpu notifies nobody (recommended)

It has no alarm actions, so it changes state in the console and nobody hears about it. You already have the topic prod-web-alerts; you can point it there instead.

```hcl
# in aws_cloudwatch_metric_alarm.db_cpu
alarm_actions = [aws_sns_topic.gaugeloom_ticket.arn]
ok_actions    = [aws_sns_topic.gaugeloom_ticket.arn]
```

### 2.2 Log group /ecs/prod-web keeps logs forever (recommended)

No retention is set, so storage grows without limit. 30 days is a common default; raise it if an audit rule needs longer.

```hcl
# in aws_cloudwatch_log_group.web
retention_in_days = 30
```

### 2.3 prod-cluster: Container Insights is off (optional)

Task-level CPU, memory and running-task counts need it (the Tier 2 task-count suggestion relies on it). It is billed as custom metrics.

```hcl
# in aws_ecs_cluster.main
setting {
  name  = "containerInsights"
  value = "enabled"
}
```

## How to approve

Reply with the item numbers to apply (for example `1, 2.1, 2.3`), `all`, or `none`. Claude edits your files only for the approved items and shows the diff.
