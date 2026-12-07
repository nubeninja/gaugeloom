"""An EKS + Aurora global database stack behind API Gateway and WAF, as a Terraform plan and a CloudFormation template.

Modelled on a real multi-module Terraform repository: everything sits in nested modules with count and
for_each, the provider region comes from a local (no constant), and an existing CloudWatch dashboard
already graphs part of the stack. The CloudFormation template describes the same resources for the
parity check of the new kinds.
"""

from __future__ import annotations

import json

REGION = "eu-west-1"
NAME = "gc-test-eu-west-1"
TAGS = {"Env": "test", "Project": "gorillaclinic"}

DASHBOARD_BODY = {
    "widgets": [
        {"type": "text", "properties": {"markdown": "# GorillaClinic test: eu-west-1\nActive region first."}},
        {
            "type": "metric",
            "properties": {
                "title": "API requests",
                "region": REGION,
                "stat": "Sum",
                "metrics": [["AWS/ApiGateway", "Count", "ApiName", NAME, "Stage", "v1", {"label": "requests"}]],
            },
        },
        {
            "type": "metric",
            "properties": {
                "title": "WAF: allowed and blocked",
                "region": REGION,
                "metrics": [
                    ["AWS/WAFV2", "AllowedRequests", "WebACL", f"{NAME}-waf", "Region", REGION, "Rule", "ALL"],
                    [".", "BlockedRequests", ".", ".", ".", ".", ".", "."],
                ],
            },
        },
        {
            "type": "metric",
            "properties": {
                "title": "Node CPU",
                "region": REGION,
                "metrics": [["ContainerInsights", "node_cpu_utilization", "ClusterName", NAME]],
            },
        },
        {
            "type": "metric",
            "properties": {
                "title": "Aurora CPU (%)",
                "region": REGION,
                "metrics": [["AWS/RDS", "CPUUtilization", "DBClusterIdentifier", NAME, {"region": REGION}]],
            },
        },
        {
            "type": "metric",
            "properties": {
                "title": "ALB requests",
                "region": REGION,
                "metrics": [
                    [
                        {
                            "expression": f"SEARCH('{{AWS/ApplicationELB,LoadBalancer}} MetricName=\"RequestCount\" {NAME}', 'Sum', 60)",
                            "id": "req",
                            "label": "Requests",
                        }
                    ]
                ],
            },
        },
    ]
}


def _res(address: str, rtype: str, values: dict, module: str = "") -> dict:
    name = address.split(".", 1)[1]
    return {
        "address": f"{module}{address}",
        "mode": "managed",
        "type": rtype,
        "name": name.split("[")[0],
        "values": {"region": REGION, **values},
    }


def _cfg(address: str, rtype: str, expressions: dict | None = None) -> dict:
    return {"address": address, "mode": "managed", "type": rtype, "expressions": expressions or {}}


def _refs(*refs: str) -> dict:
    return {"references": list(refs)}


def terraform_plan() -> dict:
    api = "module.api_gateway."
    eks = "module.eks.module.eks[0]."
    alb = "module.eks.module.alb[0]."
    aurora = "module.aurora.module.aurora[0]."
    planned = {
        "root_module": {
            "child_modules": [
                {
                    "address": "module.api_gateway",
                    "resources": [
                        _res("aws_api_gateway_rest_api.this[0]", "aws_api_gateway_rest_api", {"name": NAME, "tags": TAGS}, api),
                        _res("aws_api_gateway_resource.proxy[0]", "aws_api_gateway_resource", {"path_part": "{proxy+}"}, api),
                        *[
                            _res(f'aws_api_gateway_method.{kind}["{m}"]', "aws_api_gateway_method", {"http_method": m}, api)
                            for kind in ("root", "proxy")
                            for m in ("GET", "POST")
                        ],
                        _res("aws_api_gateway_stage.this[0]", "aws_api_gateway_stage", {"stage_name": "v1", "tags": TAGS}, api),
                        _res("aws_wafv2_web_acl_association.this[0]", "aws_wafv2_web_acl_association", {}, api),
                        _res("aws_api_gateway_domain_name.this[0]", "aws_api_gateway_domain_name", {}, api),
                    ],
                },
                {
                    "address": "module.waf",
                    "resources": [
                        _res(
                            "aws_wafv2_web_acl.this[0]",
                            "aws_wafv2_web_acl",
                            {"name": NAME, "scope": "REGIONAL", "visibility_config": [{"metric_name": f"{NAME}-waf"}], "tags": TAGS},
                            "module.waf.",
                        )
                    ],
                },
                {
                    "address": "module.eks",
                    "child_modules": [
                        {
                            "address": "module.eks.module.eks[0]",
                            "resources": [
                                _res("aws_eks_cluster.this[0]", "aws_eks_cluster", {"name": NAME, "tags": TAGS}, eks),
                                _res(
                                    'aws_eks_addon.this["amazon-cloudwatch-observability"]',
                                    "aws_eks_addon",
                                    {"addon_name": "amazon-cloudwatch-observability", "cluster_name": NAME},
                                    eks,
                                ),
                                _res(
                                    'aws_eks_node_group.this["default"]',
                                    "aws_eks_node_group",
                                    {
                                        "node_group_name": f"{NAME}-default",
                                        "scaling_config": [{"min_size": 2, "max_size": 4}],
                                        "tags": TAGS,
                                    },
                                    eks,
                                ),
                                _res("aws_eks_access_entry.this[0]", "aws_eks_access_entry", {}, eks),
                            ],
                        },
                        {
                            "address": "module.eks.module.alb[0]",
                            "resources": [
                                _res(
                                    "aws_lb.this[0]",
                                    "aws_lb",
                                    {"name": NAME, "load_balancer_type": "application", "internal": True, "tags": TAGS},
                                    alb,
                                ),
                                _res(
                                    'aws_lb_target_group.this["app"]',
                                    "aws_lb_target_group",
                                    {"name": f"{NAME}-app", "protocol": "HTTP", "target_type": "ip", "tags": TAGS},
                                    alb,
                                ),
                            ],
                        },
                    ],
                },
                {
                    "address": "module.aurora",
                    "resources": [
                        _res(
                            "aws_rds_global_cluster.this[0]",
                            "aws_rds_global_cluster",
                            {"global_cluster_identifier": "gc-test", "engine": "aurora-postgresql"},
                            "module.aurora.",
                        )
                    ],
                    "child_modules": [
                        {
                            "address": "module.aurora.module.aurora[0]",
                            "resources": [
                                _res(
                                    "aws_rds_cluster.this[0]",
                                    "aws_rds_cluster",
                                    {
                                        "cluster_identifier": NAME,
                                        "engine": "aurora-postgresql",
                                        "global_cluster_identifier": "gc-test",
                                        "tags": TAGS,
                                    },
                                    aurora,
                                ),
                                *[
                                    _res(
                                        f'aws_rds_cluster_instance.this["{i}"]',
                                        "aws_rds_cluster_instance",
                                        {
                                            "identifier": f"{NAME}-{i}",
                                            "cluster_identifier": NAME,
                                            "engine": "aurora-postgresql",
                                            "instance_class": "db.r6g.large",
                                            "tags": TAGS,
                                        },
                                        aurora,
                                    )
                                    for i in ("one", "two")
                                ],
                            ],
                        }
                    ],
                },
                {
                    "address": "module.acm",
                    "child_modules": [
                        {
                            "address": "module.acm.module.acm[0]",
                            "resources": [
                                _res(
                                    "aws_acm_certificate.this[0]",
                                    "aws_acm_certificate",
                                    {"domain_name": "api.test.example.com", "tags": TAGS},
                                    "module.acm.module.acm[0].",
                                ),
                                _res(
                                    "aws_acm_certificate_validation.this[0]",
                                    "aws_acm_certificate_validation",
                                    {},
                                    "module.acm.module.acm[0].",
                                ),
                            ],
                        }
                    ],
                },
                {
                    "address": "module.networking",
                    "child_modules": [
                        {
                            "address": "module.networking.module.vpc",
                            "resources": [
                                _res("aws_vpc.this[0]", "aws_vpc", {}, "module.networking.module.vpc."),
                                _res("aws_route_table.private[0]", "aws_route_table", {}, "module.networking.module.vpc."),
                                _res("aws_route.private_nat[0]", "aws_route", {}, "module.networking.module.vpc."),
                                _res(
                                    "aws_nat_gateway.this[0]",
                                    "aws_nat_gateway",
                                    {"connectivity_type": "public", "tags": {**TAGS, "Name": f"{NAME}-a"}},
                                    "module.networking.module.vpc.",
                                ),
                            ],
                        }
                    ],
                },
                {
                    "address": "module.route53_records",
                    "resources": [
                        _res(
                            'aws_route53_health_check.this["api"]',
                            "aws_route53_health_check",
                            {"fqdn": "api.test.example.com", "type": "HTTPS", "tags": TAGS},
                            "module.route53_records.",
                        ),
                        _res('aws_route53_record.this["api"]', "aws_route53_record", {}, "module.route53_records."),
                    ],
                },
                {
                    "address": "module.cloudwatch[0]",
                    "resources": [
                        _res(
                            "aws_cloudwatch_dashboard.this[0]",
                            "aws_cloudwatch_dashboard",
                            {"dashboard_name": "gc-test", "dashboard_body": json.dumps(DASHBOARD_BODY)},
                            "module.cloudwatch[0].",
                        )
                    ],
                },
            ]
        }
    }
    config = {
        "provider_config": {"aws": {"name": "aws", "expressions": {"region": _refs("local.region")}}},
        "root_module": {
            "module_calls": {
                "api_gateway": {
                    "module": {
                        "resources": [
                            _cfg("aws_api_gateway_rest_api.this", "aws_api_gateway_rest_api"),
                            _cfg(
                                "aws_api_gateway_resource.proxy",
                                "aws_api_gateway_resource",
                                {
                                    "parent_id": _refs(
                                        "aws_api_gateway_rest_api.this[0].root_resource_id", "aws_api_gateway_rest_api.this[0]"
                                    )
                                },
                            ),
                            _cfg(
                                "aws_api_gateway_method.root",
                                "aws_api_gateway_method",
                                {
                                    "rest_api_id": _refs("aws_api_gateway_rest_api.this[0].id", "aws_api_gateway_rest_api.this[0]"),
                                    "resource_id": _refs(
                                        "aws_api_gateway_rest_api.this[0].root_resource_id", "aws_api_gateway_rest_api.this[0]"
                                    ),
                                },
                            ),
                            _cfg(
                                "aws_api_gateway_method.proxy",
                                "aws_api_gateway_method",
                                {
                                    "rest_api_id": _refs("aws_api_gateway_rest_api.this[0].id", "aws_api_gateway_rest_api.this[0]"),
                                    "resource_id": _refs("aws_api_gateway_resource.proxy[0].id", "aws_api_gateway_resource.proxy[0]"),
                                },
                            ),
                            _cfg(
                                "aws_api_gateway_stage.this",
                                "aws_api_gateway_stage",
                                {"rest_api_id": _refs("aws_api_gateway_rest_api.this[0].id", "aws_api_gateway_rest_api.this[0]")},
                            ),
                            # The web ACL comes in as a module input, so a plan has no reference to its address.
                            _cfg(
                                "aws_wafv2_web_acl_association.this",
                                "aws_wafv2_web_acl_association",
                                {"resource_arn": _refs("aws_api_gateway_stage.this[0].arn", "aws_api_gateway_stage.this[0]")},
                            ),
                        ]
                    }
                },
                "eks": {
                    "module": {
                        "module_calls": {
                            "eks": {
                                "module": {
                                    "resources": [
                                        _cfg("aws_eks_cluster.this", "aws_eks_cluster"),
                                        _cfg(
                                            "aws_eks_addon.this",
                                            "aws_eks_addon",
                                            {"cluster_name": _refs("aws_eks_cluster.this[0].name", "aws_eks_cluster.this[0]")},
                                        ),
                                        _cfg(
                                            "aws_eks_node_group.this",
                                            "aws_eks_node_group",
                                            {"cluster_name": _refs("aws_eks_cluster.this[0].name", "aws_eks_cluster.this[0]")},
                                        ),
                                    ]
                                }
                            }
                        }
                    }
                },
                "aurora": {
                    "module": {
                        "resources": [_cfg("aws_rds_global_cluster.this", "aws_rds_global_cluster")],
                        "module_calls": {
                            "aurora": {
                                "module": {
                                    "resources": [
                                        _cfg("aws_rds_cluster.this", "aws_rds_cluster"),
                                        _cfg(
                                            "aws_rds_cluster_instance.this",
                                            "aws_rds_cluster_instance",
                                            {"cluster_identifier": _refs("aws_rds_cluster.this[0].id", "aws_rds_cluster.this[0]")},
                                        ),
                                    ]
                                }
                            }
                        },
                    }
                },
            }
        },
    }
    changes = [
        {
            "address": "module.networking.module.vpc.aws_nat_gateway.this[0]",
            "change": {"actions": ["create"], "after_unknown": {"id": True}},
        },
        {
            "address": "module.acm.module.acm[0].aws_acm_certificate.this[0]",
            "change": {"actions": ["create"], "after_unknown": {"arn": True}},
        },
    ]
    return {"format_version": "1.2", "planned_values": planned, "configuration": config, "resource_changes": changes}


def cloudformation_template() -> dict:
    """The same new kinds as the plan, for the parity check."""
    tags = [{"Key": k, "Value": v} for k, v in TAGS.items()]
    return {
        "Resources": {
            "WebAcl": {
                "Type": "AWS::WAFv2::WebACL",
                "Properties": {"Name": NAME, "Scope": "REGIONAL", "VisibilityConfig": {"MetricName": f"{NAME}-waf"}, "Tags": tags},
            },
            "Cluster": {"Type": "AWS::EKS::Cluster", "Properties": {"Name": NAME, "Tags": tags}},
            "Observability": {
                "Type": "AWS::EKS::Addon",
                "Properties": {"AddonName": "amazon-cloudwatch-observability", "ClusterName": {"Ref": "Cluster"}},
            },
            "Nodes": {
                "Type": "AWS::EKS::Nodegroup",
                "Properties": {
                    "NodegroupName": f"{NAME}-default",
                    "ClusterName": {"Ref": "Cluster"},
                    "ScalingConfig": {"MinSize": 2, "MaxSize": 4},
                    "Tags": {k: v for k, v in TAGS.items()},
                },
            },
            "Global": {
                "Type": "AWS::RDS::GlobalCluster",
                "Properties": {"GlobalClusterIdentifier": "gc-test", "Engine": "aurora-postgresql"},
            },
            "Db": {
                "Type": "AWS::RDS::DBCluster",
                "Properties": {
                    "DBClusterIdentifier": NAME,
                    "Engine": "aurora-postgresql",
                    "GlobalClusterIdentifier": {"Ref": "Global"},
                    "Tags": tags,
                },
            },
            **{
                f"Db{i.capitalize()}": {
                    "Type": "AWS::RDS::DBInstance",
                    "Properties": {
                        "DBInstanceIdentifier": f"{NAME}-{i}",
                        "DBClusterIdentifier": {"Ref": "Db"},
                        "Engine": "aurora-postgresql",
                        "DBInstanceClass": "db.r6g.large",
                        "Tags": tags,
                    },
                }
                for i in ("one", "two")
            },
            "Cert": {"Type": "AWS::CertificateManager::Certificate", "Properties": {"DomainName": "api.test.example.com", "Tags": tags}},
            "Nat": {
                "Type": "AWS::EC2::NatGateway",
                "Properties": {"ConnectivityType": "public", "Tags": [*tags, {"Key": "Name", "Value": f"{NAME}-a"}]},
            },
            "Check": {
                "Type": "AWS::Route53::HealthCheck",
                "Properties": {
                    "HealthCheckConfig": {"Type": "HTTPS", "FullyQualifiedDomainName": "api.test.example.com"},
                    "HealthCheckTags": tags,
                },
            },
        }
    }
