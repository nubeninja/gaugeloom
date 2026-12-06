"""Build terraform.state.json for the three-tier fixture: what `terraform show -json` prints for an
applied stack. Values are filled in as AWS would after apply (ARNs, IDs, references resolved), so the
reader has to recover relations by value. Run from this directory: python3 tfstate.py
"""

import json
from pathlib import Path

ACCT, REGION = "123456789012", "eu-west-1"
TAGS = {"Environment": "prod", "Team": "web"}
LB = f"arn:aws:elasticloadbalancing:{REGION}:{ACCT}:loadbalancer/app/prod-web-alb/50dc6c495c0c9188"
TG = f"arn:aws:elasticloadbalancing:{REGION}:{ACCT}:targetgroup/prod-web-tg/73e2d6bc24d8a067"
LISTENER = f"arn:aws:elasticloadbalancing:{REGION}:{ACCT}:listener/app/prod-web-alb/50dc6c495c0c9188/f2f7dc8efc522ab2"
CLUSTER = f"arn:aws:ecs:{REGION}:{ACCT}:cluster/prod-cluster"
SERVICE = f"arn:aws:ecs:{REGION}:{ACCT}:service/prod-cluster/prod-web"
DB = f"arn:aws:rds:{REGION}:{ACCT}:db:prod-db"
TOPIC = f"arn:aws:sns:{REGION}:{ACCT}:prod-web-alerts"


def res(address, values):
    rtype, name = address.split(".")
    return {
        "address": address,
        "mode": "managed",
        "type": rtype,
        "name": name,
        "provider_name": "registry.terraform.io/hashicorp/aws",
        "schema_version": 0,
        "values": values,
    }


RESOURCES = [
    res(
        "aws_lb.web",
        {
            "arn": LB,
            "id": LB,
            "arn_suffix": "app/prod-web-alb/50dc6c495c0c9188",
            "name": "prod-web-alb",
            "load_balancer_type": "application",
            "internal": False,
            "dns_name": "prod-web-alb-1.eu-west-1.elb.amazonaws.com",
            "tags": TAGS,
            "tags_all": TAGS,
        },
    ),
    res(
        "aws_lb_target_group.web",
        {
            "arn": TG,
            "id": TG,
            "arn_suffix": "targetgroup/prod-web-tg/73e2d6bc24d8a067",
            "name": "prod-web-tg",
            "protocol": "HTTP",
            "port": 8080,
            "target_type": "ip",
            "tags": TAGS,
            "tags_all": TAGS,
        },
    ),
    res(
        "aws_lb_listener.https",
        {
            "arn": LISTENER,
            "id": LISTENER,
            "port": 443,
            "protocol": "HTTPS",
            "load_balancer_arn": LB,
            "default_action": [{"type": "forward", "target_group_arn": TG}],
        },
    ),
    res("aws_ecs_cluster.main", {"arn": CLUSTER, "id": CLUSTER, "name": "prod-cluster", "tags": TAGS, "tags_all": TAGS}),
    res(
        "aws_cloudwatch_log_group.web",
        {
            "arn": f"arn:aws:logs:{REGION}:{ACCT}:log-group:/ecs/prod-web",
            "id": "/ecs/prod-web",
            "name": "/ecs/prod-web",
            "retention_in_days": 0,
        },
    ),
    res(
        "aws_ecs_service.web",
        {
            "id": SERVICE,
            "name": "prod-web",
            "cluster": CLUSTER,
            "launch_type": "FARGATE",
            "desired_count": 3,
            "load_balancer": [{"target_group_arn": TG, "container_name": "web", "container_port": 8080, "elb_name": ""}],
            "tags": TAGS,
            "tags_all": TAGS,
        },
    ),
    res(
        "aws_appautoscaling_target.web",
        {
            "id": "service/prod-cluster/prod-web",
            "resource_id": "service/prod-cluster/prod-web",
            "max_capacity": 12,
            "min_capacity": 3,
            "scalable_dimension": "ecs:service:DesiredCount",
            "service_namespace": "ecs",
        },
    ),
    res(
        "aws_db_instance.main",
        {
            "arn": DB,
            "id": "db-4WQGQ5YQHTJYXJ4QZ2ZQXN7VBM",
            "identifier": "prod-db",
            "engine": "postgres",
            "instance_class": "db.r6g.large",
            "allocated_storage": 200,
            "multi_az": True,
            "endpoint": "prod-db.abc123.eu-west-1.rds.amazonaws.com:5432",
            "tags": TAGS,
            "tags_all": TAGS,
        },
    ),
    res(
        "aws_sns_topic.alerts", {"arn": TOPIC, "id": TOPIC, "name": "prod-web-alerts", "fifo_topic": False, "tags": TAGS, "tags_all": TAGS}
    ),
    res(
        "aws_cloudwatch_metric_alarm.db_cpu",
        {
            "arn": f"arn:aws:cloudwatch:{REGION}:{ACCT}:alarm:prod-db-cpu",
            "id": "prod-db-cpu",
            "alarm_name": "prod-db-cpu",
            "namespace": "AWS/RDS",
            "metric_name": "CPUUtilization",
            "threshold": 80,
            "dimensions": {"DBInstanceIdentifier": "prod-db"},
        },
    ),
]

if __name__ == "__main__":
    state = {"format_version": "1.0", "terraform_version": "1.9.8", "values": {"root_module": {"resources": RESOURCES}}}
    Path("three-tier/terraform.state.json").write_text(json.dumps(state, indent=1) + "\n")
