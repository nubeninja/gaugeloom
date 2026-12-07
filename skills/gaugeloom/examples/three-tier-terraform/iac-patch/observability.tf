# Alarms, alert topics and a dashboard for prod. A proposal: review it, then copy it into the
# module that defines the resources it references. Everything here carries the MadeUsing tag where the resource type allows tags.

variable "observability_alert_email" {
  type        = string
  default     = ""
  description = "Optional email subscribed to both alert topics"
}

variable "observability_region" {
  type        = string
  default     = "eu-west-1"
  description = "Region shown in the dashboard widgets"
}

resource "aws_sns_topic" "observability_page" {
  name = "prod-alerts-page"
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_sns_topic" "observability_ticket" {
  name = "prod-alerts-ticket"
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_sns_topic_subscription" "observability_email" {
  for_each  = var.observability_alert_email == "" ? {} : { page = aws_sns_topic.observability_page.arn, ticket = aws_sns_topic.observability_ticket.arn }
  topic_arn = each.value
  protocol  = "email"
  endpoint  = var.observability_alert_email
}

resource "aws_cloudwatch_metric_alarm" "prod_db_free_storage_low" {
  alarm_name          = "prod-db-free-storage-low"
  alarm_description   = "A full disk stops writes; this is a definite, imminent outage. First action: Increase allocated storage (no downtime on most engines) and find what grew. Threshold: less than 20% of the 200 GiB allocated in the IaC is free (80% used, your limit answer). Severity: page."
  evaluation_periods  = 5
  datapoints_to_alarm = 5
  threshold           = 42949672960.0
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "notBreaching"
  namespace           = "AWS/RDS"
  metric_name         = "FreeStorageSpace"
  period              = 60
  statistic           = "Minimum"
  dimensions = {
    DBInstanceIdentifier = aws_db_instance.main.identifier
  }
  alarm_actions       = [aws_sns_topic.observability_page.arn]
  ok_actions          = [aws_sns_topic.observability_page.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_no_live_tasks" {
  alarm_name          = "prod-web-no-live-tasks"
  alarm_description   = "With no tasks, every request to the service fails. First action: Check the service events for failed task starts (image pull, health check, capacity) and the last deploy. Threshold: zero live tasks means the service is down. Severity: page."
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  threshold           = 1.0
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  namespace           = "AWS/ECS"
  metric_name         = "LiveTaskCount"
  period              = 60
  statistic           = "Minimum"
  dimensions = {
    ClusterName = aws_ecs_cluster.main.name
    ServiceName = aws_ecs_service.web.name
  }
  alarm_actions       = [aws_sns_topic.observability_page.arn]
  ok_actions          = [aws_sns_topic.observability_page.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_alb_slo_burn_fast_long" {
  alarm_name          = "prod-web-alb-slo-burn-fast-long"
  alarm_description   = "Child of prod-web-alb-slo-burn-fast (1h window). No actions; the composite alarm notifies."
  evaluation_periods  = 1
  datapoints_to_alarm = 1
  threshold           = 1.344
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
  metric_query {
    id          = "rate"
    expression  = "100 * (FILL(e0, 0) + FILL(e1, 0)) / total"
    label       = "error ratio %"
    return_data = true
  }
  metric_query {
    id          = "e0"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "HTTPCode_Target_5XX_Count"
      period      = 3600
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
  metric_query {
    id          = "e1"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "HTTPCode_ELB_5XX_Count"
      period      = 3600
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
  metric_query {
    id          = "total"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "RequestCount"
      period      = 3600
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_alb_slo_burn_fast_short" {
  alarm_name          = "prod-web-alb-slo-burn-fast-short"
  alarm_description   = "Child of prod-web-alb-slo-burn-fast (5m window). No actions; the composite alarm notifies."
  evaluation_periods  = 1
  datapoints_to_alarm = 1
  threshold           = 1.344
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
  metric_query {
    id          = "rate"
    expression  = "100 * (FILL(e0, 0) + FILL(e1, 0)) / total"
    label       = "error ratio %"
    return_data = true
  }
  metric_query {
    id          = "e0"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "HTTPCode_Target_5XX_Count"
      period      = 300
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
  metric_query {
    id          = "e1"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "HTTPCode_ELB_5XX_Count"
      period      = 300
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
  metric_query {
    id          = "total"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "RequestCount"
      period      = 300
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
}

resource "aws_cloudwatch_composite_alarm" "prod_web_alb_slo_burn_fast" {
  alarm_name        = "prod-web-alb-slo-burn-fast"
  alarm_description = "Users of 'Browse and buy' are getting errors fast enough to exhaust the error budget. First action: Check the latest deploy first and roll back if it correlates; then follow the failing dependency on the dashboard's top row. If the budget is spent, freeze feature deploys until it recovers (your error budget policy). Threshold: error ratio above 1.344% in both the 1h and 5m windows spends 2% of a 28-day budget in 1 hour for a 99.9% SLO. Severity: page."
  alarm_rule        = "ALARM(\"${aws_cloudwatch_metric_alarm.prod_web_alb_slo_burn_fast_long.alarm_name}\") AND ALARM(\"${aws_cloudwatch_metric_alarm.prod_web_alb_slo_burn_fast_short.alarm_name}\")"
  alarm_actions     = [aws_sns_topic.observability_page.arn]
  ok_actions        = [aws_sns_topic.observability_page.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_alb_slo_latency" {
  alarm_name          = "prod-web-alb-slo-latency"
  alarm_description   = "Users of 'Browse and buy' wait longer than the target you set. First action: Compare with the last deploy and the downstream latency panels (database, functions) to find the slow hop. Threshold: your target: 99% of requests under 800 ms, held for 15 minutes. Severity: page."
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  threshold           = 0.8
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "TargetResponseTime"
  period              = 300
  extended_statistic  = "p99"
  dimensions = {
    LoadBalancer = aws_lb.web.arn_suffix
  }
  alarm_actions       = [aws_sns_topic.observability_page.arn]
  ok_actions          = [aws_sns_topic.observability_page.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_tg_no_healthy_targets" {
  alarm_name          = "prod-web-tg-no-healthy-targets"
  alarm_description   = "Every request to this target group fails. First action: Check the service's tasks or instances and their health-check endpoint; roll back a bad deploy. Threshold: zero healthy targets for 2 minutes is an outage. Severity: page."
  evaluation_periods  = 2
  datapoints_to_alarm = 2
  threshold           = 1.0
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HealthyHostCount"
  period              = 60
  statistic           = "Minimum"
  dimensions = {
    TargetGroup = aws_lb_target_group.web.arn_suffix
    LoadBalancer = aws_lb.web.arn_suffix
  }
  alarm_actions       = [aws_sns_topic.observability_page.arn]
  ok_actions          = [aws_sns_topic.observability_page.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_db_read_latency" {
  alarm_name          = "prod-db-read-latency"
  alarm_description   = "Slow storage reads make every query slow. First action: Check IOPS and throughput limits for the volume type and the queries driving reads. Threshold: 20 ms per read, your answer. Severity: ticket."
  evaluation_periods  = 5
  datapoints_to_alarm = 5
  threshold           = 0.02
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  namespace           = "AWS/RDS"
  metric_name         = "ReadLatency"
  period              = 60
  extended_statistic  = "p90"
  dimensions = {
    DBInstanceIdentifier = aws_db_instance.main.identifier
  }
  alarm_actions       = [aws_sns_topic.observability_ticket.arn]
  ok_actions          = [aws_sns_topic.observability_ticket.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_cpu_high" {
  alarm_name          = "prod-web-cpu-high"
  alarm_description   = "CPU saturation slows every request before autoscaling catches up. First action: Check whether autoscaling is at max; raise max capacity or task CPU. Threshold: 75% cpu, where you said users start to feel it. Severity: ticket."
  evaluation_periods  = 5
  datapoints_to_alarm = 5
  threshold           = 75.0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  namespace           = "AWS/ECS"
  metric_name         = "CPUUtilization"
  period              = 60
  statistic           = "Average"
  dimensions = {
    ClusterName = aws_ecs_cluster.main.name
    ServiceName = aws_ecs_service.web.name
  }
  alarm_actions       = [aws_sns_topic.observability_ticket.arn]
  ok_actions          = [aws_sns_topic.observability_ticket.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_memory_high" {
  alarm_name          = "prod-web-memory-high"
  alarm_description   = "Tasks over their memory limit are killed and restarted. First action: Look for a leak after the last deploy; raise task memory if usage is legitimate. Threshold: 85% memory, where you said users start to feel it. Severity: ticket."
  evaluation_periods  = 5
  datapoints_to_alarm = 5
  threshold           = 85.0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  namespace           = "AWS/ECS"
  metric_name         = "MemoryUtilization"
  period              = 60
  statistic           = "Average"
  dimensions = {
    ClusterName = aws_ecs_cluster.main.name
    ServiceName = aws_ecs_service.web.name
  }
  alarm_actions       = [aws_sns_topic.observability_ticket.arn]
  ok_actions          = [aws_sns_topic.observability_ticket.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_alb_rejected_connections" {
  alarm_name          = "prod-web-alb-rejected-connections"
  alarm_description   = "The load balancer hit its connection limit and turned users away. First action: Check for a traffic spike or slow targets holding connections open. Threshold: any rejected connection on 3 of 5 minutes. Severity: ticket."
  evaluation_periods  = 5
  datapoints_to_alarm = 3
  threshold           = 0.0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "RejectedConnectionCount"
  period              = 60
  statistic           = "Sum"
  dimensions = {
    LoadBalancer = aws_lb.web.arn_suffix
  }
  alarm_actions       = [aws_sns_topic.observability_ticket.arn]
  ok_actions          = [aws_sns_topic.observability_ticket.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_alb_slo_burn_slow_long" {
  alarm_name          = "prod-web-alb-slo-burn-slow-long"
  alarm_description   = "Child of prod-web-alb-slo-burn-slow (6h window). No actions; the composite alarm notifies."
  evaluation_periods  = 1
  datapoints_to_alarm = 1
  threshold           = 0.56
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
  metric_query {
    id          = "rate"
    expression  = "100 * (FILL(e0, 0) + FILL(e1, 0)) / total"
    label       = "error ratio %"
    return_data = true
  }
  metric_query {
    id          = "e0"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "HTTPCode_Target_5XX_Count"
      period      = 21600
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
  metric_query {
    id          = "e1"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "HTTPCode_ELB_5XX_Count"
      period      = 21600
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
  metric_query {
    id          = "total"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "RequestCount"
      period      = 21600
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_alb_slo_burn_slow_short" {
  alarm_name          = "prod-web-alb-slo-burn-slow-short"
  alarm_description   = "Child of prod-web-alb-slo-burn-slow (30m window). No actions; the composite alarm notifies."
  evaluation_periods  = 1
  datapoints_to_alarm = 1
  threshold           = 0.56
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
  metric_query {
    id          = "rate"
    expression  = "100 * (FILL(e0, 0) + FILL(e1, 0)) / total"
    label       = "error ratio %"
    return_data = true
  }
  metric_query {
    id          = "e0"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "HTTPCode_Target_5XX_Count"
      period      = 1800
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
  metric_query {
    id          = "e1"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "HTTPCode_ELB_5XX_Count"
      period      = 1800
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
  metric_query {
    id          = "total"
    return_data = false
    metric {
      namespace   = "AWS/ApplicationELB"
      metric_name = "RequestCount"
      period      = 1800
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.web.arn_suffix
      }
    }
  }
}

resource "aws_cloudwatch_composite_alarm" "prod_web_alb_slo_burn_slow" {
  alarm_name        = "prod-web-alb-slo-burn-slow"
  alarm_description = "Users of 'Browse and buy' are getting errors fast enough to exhaust the error budget. First action: Check the latest deploy first and roll back if it correlates; then follow the failing dependency on the dashboard's top row. If the budget is spent, freeze feature deploys until it recovers (your error budget policy). Threshold: error ratio above 0.56% in both the 6h and 30m windows spends 5% of a 28-day budget in 6 hours for a 99.9% SLO. Severity: ticket."
  alarm_rule        = "ALARM(\"${aws_cloudwatch_metric_alarm.prod_web_alb_slo_burn_slow_long.alarm_name}\") AND ALARM(\"${aws_cloudwatch_metric_alarm.prod_web_alb_slo_burn_slow_short.alarm_name}\")"
  alarm_actions     = [aws_sns_topic.observability_ticket.arn]
  ok_actions        = [aws_sns_topic.observability_ticket.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_alerts_failed_to_redrive" {
  alarm_name          = "prod-web-alerts-failed-to-redrive"
  alarm_description   = "Messages that failed delivery could not be moved to the subscription's dead-letter queue, so they are gone. First action: Check the DLQ's access policy allows the topic to send, and that the queue still exists. Threshold: a failed message that could not be parked is lost. Severity: ticket."
  evaluation_periods  = 1
  datapoints_to_alarm = 1
  threshold           = 0.0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  namespace           = "AWS/SNS"
  metric_name         = "NumberOfNotificationsFailedToRedriveToDlq"
  period              = 300
  statistic           = "Sum"
  dimensions = {
    TopicName = aws_sns_topic.alerts.name
  }
  alarm_actions       = [aws_sns_topic.observability_ticket.arn]
  ok_actions          = [aws_sns_topic.observability_ticket.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_alerts_notifications_failed" {
  alarm_name          = "prod-web-alerts-notifications-failed"
  alarm_description   = "Subscribers, possibly including your alerting, are missing messages. First action: Check the failing subscription's endpoint and the topic's delivery logs. Threshold: any failed delivery. Severity: ticket."
  evaluation_periods  = 1
  datapoints_to_alarm = 1
  threshold           = 0.0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  namespace           = "AWS/SNS"
  metric_name         = "NumberOfNotificationsFailed"
  period              = 300
  statistic           = "Sum"
  dimensions = {
    TopicName = aws_sns_topic.alerts.name
  }
  alarm_actions       = [aws_sns_topic.observability_ticket.arn]
  ok_actions          = [aws_sns_topic.observability_ticket.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_metric_alarm" "prod_web_tg_unhealthy_targets" {
  alarm_name          = "prod-web-tg-unhealthy-targets"
  alarm_description   = "Reduced capacity; the next failure may become an outage. First action: Look at why targets fail health checks (crash loop, slow start, dependency). Threshold: a target unhealthy for 10 minutes has not recovered on its own. Severity: ticket."
  evaluation_periods  = 10
  datapoints_to_alarm = 10
  threshold           = 1.0
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "UnHealthyHostCount"
  period              = 60
  statistic           = "Maximum"
  dimensions = {
    TargetGroup = aws_lb_target_group.web.arn_suffix
    LoadBalancer = aws_lb.web.arn_suffix
  }
  alarm_actions       = [aws_sns_topic.observability_ticket.arn]
  ok_actions          = [aws_sns_topic.observability_ticket.arn]
  tags = {
    Environment = "prod"
    Team        = "web"
    MadeUsing   = "gaugeloom"
  }
}

resource "aws_cloudwatch_dashboard" "observability" {
  dashboard_name = "prod-overview"
  dashboard_body = templatefile("${path.module}/observability-dashboard.json.tftpl", {
    observability_region = var.observability_region
    ProdWebAlbLoadBalancer = aws_lb.web.arn_suffix
    ProdWebTgTargetGroup = aws_lb_target_group.web.arn_suffix
  })
}

output "observability_page_topic_arn" {
  value       = aws_sns_topic.observability_page.arn
  description = "Subscribe your pager here"
}

output "observability_ticket_topic_arn" {
  value       = aws_sns_topic.observability_ticket.arn
  description = "Subscribe your ticket queue or chat channel here"
}
