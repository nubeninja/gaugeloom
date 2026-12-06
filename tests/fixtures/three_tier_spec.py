"""Compact plan spec for the three-tier fixture (ALB, ECS on Fargate, RDS). Mirrors cloudformation.yaml."""

from tfplan import R

TAGS = {"Environment": "prod", "Team": "web"}

THREE_TIER = [
    R(
        "aws_lb.web",
        {"name": "prod-web-alb", "load_balancer_type": "application", "internal": False, "tags": TAGS, "tags_all": TAGS},
        unknown=["arn_suffix", "dns_name"],
    ),
    R(
        "aws_lb_target_group.web",
        {"name": "prod-web-tg", "protocol": "HTTP", "port": 8080, "target_type": "ip", "tags": TAGS, "tags_all": TAGS},
        unknown=["arn_suffix"],
    ),
    R(
        "aws_lb_listener.https",
        {"port": 443, "protocol": "HTTPS"},
        unknown=["load_balancer_arn", "default_action"],
        refs={"load_balancer_arn": ["aws_lb.web.arn"], "default_action": ["aws_lb_target_group.web.arn"]},
    ),
    R("aws_ecs_cluster.main", {"name": "prod-cluster", "tags": TAGS, "tags_all": TAGS}),
    R("aws_cloudwatch_log_group.web", {"name": "/ecs/prod-web", "retention_in_days": 0}),
    R(
        "aws_ecs_service.web",
        {"name": "prod-web", "launch_type": "FARGATE", "desired_count": 3, "tags": TAGS, "tags_all": TAGS},
        unknown=["cluster", "load_balancer"],
        refs={"cluster": ["aws_ecs_cluster.main.id"], "load_balancer": ["aws_lb_target_group.web.arn"]},
    ),
    R(
        "aws_appautoscaling_target.web",
        {"max_capacity": 12, "min_capacity": 3, "scalable_dimension": "ecs:service:DesiredCount", "service_namespace": "ecs"},
        unknown=["resource_id"],
        refs={"resource_id": ["aws_ecs_cluster.main.name", "aws_ecs_service.web.name"]},
    ),
    R(
        "aws_db_instance.main",
        {
            "identifier": "prod-db",
            "engine": "postgres",
            "instance_class": "db.r6g.large",
            "allocated_storage": 200,
            "multi_az": True,
            "tags": TAGS,
            "tags_all": TAGS,
        },
        unknown=["endpoint"],
    ),
    R("aws_sns_topic.alerts", {"name": "prod-web-alerts", "fifo_topic": False, "tags": TAGS, "tags_all": TAGS}),
    R(
        "aws_cloudwatch_metric_alarm.db_cpu",
        {
            "alarm_name": "prod-db-cpu",
            "namespace": "AWS/RDS",
            "metric_name": "CPUUtilization",
            "threshold": 80,
            "dimensions": {"DBInstanceIdentifier": "prod-db"},
        },
        refs={"dimensions": ["aws_db_instance.main.identifier"]},
    ),
]
