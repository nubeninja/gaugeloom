"""Build a normalized inventory from IaC.

Two readers serve four formats:

* CloudFormation reader: CloudFormation templates (YAML or JSON) and CDK output
  (``cdk.out/*.template.json`` after ``cdk synth``).
* Terraform plan reader: Terraform and OpenTofu plan JSON
  (``terraform show -json plan.out`` / ``tofu show -json plan.out``).

HCL is never parsed. Values that cannot be resolved offline are flagged, never guessed.
The inventory is the contract: one architecture in all four formats must give the same
``resources`` and ``relations`` (see ``comparable()``).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from . import conventions as conv
from . import observability as obs

SCHEMA_VERSION = 1

# ---------------------------------------------------------------------------
# Resource kinds. Each source type maps to one normalized kind.
# ---------------------------------------------------------------------------

CFN_KINDS = {
    "AWS::Lambda::Function": "lambda_function",
    "AWS::Serverless::Function": "lambda_function",
    "AWS::SQS::Queue": "sqs_queue",
    "AWS::DynamoDB::Table": "dynamodb_table",
    "AWS::DynamoDB::GlobalTable": "dynamodb_table",
    "AWS::Serverless::SimpleTable": "dynamodb_table",
    "AWS::RDS::DBInstance": "rds_instance",
    "AWS::RDS::DBCluster": "rds_cluster",
    "AWS::ElasticLoadBalancingV2::LoadBalancer": "load_balancer",
    "AWS::ElasticLoadBalancingV2::TargetGroup": "target_group",
    "AWS::ECS::Service": "ecs_service",
    "AWS::ECS::Cluster": "ecs_cluster",
    "AWS::EC2::Instance": "ec2_instance",
    "AWS::AutoScaling::AutoScalingGroup": "autoscaling_group",
    "AWS::ApplicationAutoScaling::ScalableTarget": "scalable_target",
    "AWS::ApiGateway::RestApi": "apigw_rest_api",
    "AWS::Serverless::Api": "apigw_rest_api",
    "AWS::ApiGateway::Stage": "apigw_stage",
    "AWS::ApiGatewayV2::Api": "apigw_v2_api",
    "AWS::Serverless::HttpApi": "apigw_v2_api",
    "AWS::ApiGatewayV2::Stage": "apigw_stage",
    "AWS::Events::Rule": "event_rule",
    "AWS::Scheduler::Schedule": "schedule",
    "AWS::SNS::Topic": "sns_topic",
    "AWS::StepFunctions::StateMachine": "state_machine",
    "AWS::Serverless::StateMachine": "state_machine",
    "AWS::EKS::Cluster": "eks_cluster",
    "AWS::EKS::Nodegroup": "eks_node_group",
    "AWS::RDS::GlobalCluster": "rds_global_cluster",
    "AWS::EC2::NatGateway": "nat_gateway",
    "AWS::WAFv2::WebACL": "waf_web_acl",
    "AWS::CertificateManager::Certificate": "acm_certificate",
    "AWS::Route53::HealthCheck": "route53_health_check",
    "AWS::APS::Workspace": "prometheus_workspace",
    "AWS::Grafana::Workspace": "grafana_workspace",
}

TF_KINDS = {
    "aws_lambda_function": "lambda_function",
    "aws_sqs_queue": "sqs_queue",
    "aws_dynamodb_table": "dynamodb_table",
    "aws_db_instance": "rds_instance",
    "aws_rds_cluster": "rds_cluster",
    "aws_lb": "load_balancer",
    "aws_alb": "load_balancer",
    "aws_lb_target_group": "target_group",
    "aws_alb_target_group": "target_group",
    "aws_ecs_service": "ecs_service",
    "aws_ecs_cluster": "ecs_cluster",
    "aws_instance": "ec2_instance",
    "aws_autoscaling_group": "autoscaling_group",
    "aws_appautoscaling_target": "scalable_target",
    "aws_api_gateway_rest_api": "apigw_rest_api",
    "aws_api_gateway_stage": "apigw_stage",
    "aws_apigatewayv2_api": "apigw_v2_api",
    "aws_apigatewayv2_stage": "apigw_stage",
    "aws_cloudwatch_event_rule": "event_rule",
    "aws_scheduler_schedule": "schedule",
    "aws_sns_topic": "sns_topic",
    "aws_sfn_state_machine": "state_machine",
    "aws_eks_cluster": "eks_cluster",
    "aws_eks_node_group": "eks_node_group",
    "aws_rds_cluster_instance": "rds_instance",
    "aws_rds_global_cluster": "rds_global_cluster",
    "aws_nat_gateway": "nat_gateway",
    "aws_wafv2_web_acl": "waf_web_acl",
    "aws_acm_certificate": "acm_certificate",
    "aws_route53_health_check": "route53_health_check",
    "aws_prometheus_workspace": "prometheus_workspace",
    "aws_grafana_workspace": "grafana_workspace",
}

# Helper types read for relations and routes, never listed as resources.
CFN_HELPERS = {
    "AWS::Lambda::EventSourceMapping",
    "AWS::SNS::Subscription",
    "AWS::ApiGateway::Method",
    "AWS::ApiGateway::Resource",
    "AWS::ApiGatewayV2::Route",
    "AWS::ApiGatewayV2::Integration",
    "AWS::Lambda::Permission",
    "AWS::Lambda::EventInvokeConfig",
    "AWS::ElasticLoadBalancingV2::Listener",
    "AWS::ElasticLoadBalancingV2::ListenerRule",
    "AWS::CloudWatch::Alarm",
    "AWS::CloudWatch::CompositeAlarm",
    "AWS::ApiGateway::Deployment",
    "AWS::ApiGatewayV2::Deployment",
    "AWS::WAFv2::WebACLAssociation",
    "AWS::EKS::Addon",
}

# Types with no monitoring design of their own (networking, identity, packaging).
IGNORED_PREFIXES = (
    "AWS::IAM::",
    "AWS::Logs::",
    "AWS::KMS::",
    "AWS::CDK::",
    "Custom::",
    "AWS::EC2::VPC",
    "AWS::EC2::Subnet",
    "AWS::EC2::SecurityGroup",
    "AWS::EC2::RouteTable",
    "AWS::EC2::Route",
    "AWS::EC2::InternetGateway",
    "AWS::EC2::EIP",
    "AWS::EC2::VPCEndpoint",
    "AWS::EC2::LaunchTemplate",
    "AWS::ECS::TaskDefinition",
    "AWS::Lambda::Version",
    "AWS::Lambda::Alias",
    "AWS::Lambda::LayerVersion",
    "AWS::RDS::DBSubnetGroup",
    "AWS::RDS::DBParameterGroup",
    "AWS::RDS::DBClusterParameterGroup",
    "AWS::SQS::QueuePolicy",
    "AWS::SNS::TopicPolicy",
    "AWS::SecretsManager::",
    "AWS::SSM::",
    "AWS::S3::BucketPolicy",
    "AWS::ApplicationAutoScaling::ScalingPolicy",
    "AWS::AutoScaling::LaunchConfiguration",
    "AWS::Route53::HostedZone",
    "AWS::Route53::RecordSet",
    "AWS::ECR::",
    "AWS::ApiGateway::Account",
    "AWS::ApiGateway::DomainName",
    "AWS::ApiGateway::BasePathMapping",
    "AWS::ApiGatewayV2::VpcLink",
    "AWS::EKS::AccessEntry",
    "AWS::EKS::PodIdentityAssociation",
)

TF_HELPERS = {
    "aws_lambda_event_source_mapping",
    "aws_sns_topic_subscription",
    "aws_api_gateway_method",
    "aws_api_gateway_resource",
    "aws_api_gateway_integration",
    "aws_apigatewayv2_route",
    "aws_apigatewayv2_integration",
    "aws_lambda_permission",
    "aws_lambda_function_event_invoke_config",
    "aws_cloudwatch_event_target",
    "aws_lb_listener",
    "aws_lb_listener_rule",
    "aws_cloudwatch_metric_alarm",
    "aws_cloudwatch_composite_alarm",
    "aws_wafv2_web_acl_association",
    "aws_eks_addon",
}

TF_IGNORED_PREFIXES = (
    "aws_iam_",
    "aws_cloudwatch_log",
    "aws_kms_",
    "aws_vpc",
    "aws_subnet",
    "aws_security_group",
    "aws_route_table",
    "aws_route53_zone",
    "aws_route53_record",
    "aws_route53_resolver_",
    "aws_internet_gateway",
    "aws_egress_only_internet_gateway",
    "aws_eip",
    "aws_launch_template",
    "aws_ecs_task_definition",
    "aws_lambda_alias",
    "aws_lambda_layer_version",
    "aws_db_subnet_group",
    "aws_db_parameter_group",
    "aws_rds_cluster_parameter_group",
    "aws_sqs_queue_policy",
    "aws_sns_topic_policy",
    "aws_secretsmanager_",
    "aws_ssm_",
    "aws_s3_bucket_policy",
    "aws_appautoscaling_policy",
    "aws_api_gateway_deployment",
    "aws_vpc_security_group",
    "aws_lb_target_group_attachment",
    "aws_cloudwatch_dashboard",
    "aws_sqs_queue_redrive_policy",
    "aws_default_",
    "aws_acm_certificate_validation",
    "aws_api_gateway_account",
    "aws_api_gateway_base_path_mapping",
    "aws_api_gateway_domain_name",
    "aws_api_gateway_method_settings",
    "aws_apigatewayv2_vpc_link",
    "aws_ecr_",
    "aws_eks_access_",
    "aws_eks_pod_identity_association",
)
# Exact types with no monitoring of their own. Kept apart from the prefixes above because a
# prefix such as "aws_route" would also swallow aws_route53_health_check.
TF_IGNORED_TYPES = {"aws_route", "aws_main_route_table_association"}

ENV_TAG_KEYS = {"environment", "env", "stage"}


class Unresolved(str):
    """A value that cannot be known offline. Rendered as ``<unresolved:reason>``."""


def unresolved(reason: str) -> Unresolved:
    return Unresolved(f"<unresolved:{reason}>")


def is_unresolved(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("<unresolved:")


# ---------------------------------------------------------------------------
# Inventory model helpers
# ---------------------------------------------------------------------------


# Kinds that have no name attribute: a Name tag or a domain name labels them instead, and a
# missing one is not an unresolved name.
NAMELESS_KINDS = {"nat_gateway", "route53_health_check"}


def _resource(kind: str, logical_id: str, source_type: str, name: Any, props: dict, tags: dict) -> dict:
    flags = []
    label = None
    if kind in NAMELESS_KINDS:
        tagged = tags.get("Name")
        label = tagged if tagged and not is_unresolved(tagged) else props.get("fqdn")
        label = label if isinstance(label, str) and not is_unresolved(label) else None
    elif name is None or is_unresolved(name):
        flags.append("name_unresolved")
    for k, v in props.items():
        if is_unresolved(v):
            flags.append(f"{k}_unresolved")
    return {
        "kind": kind,
        "id": logical_id,
        "name": None if (name is None or is_unresolved(name)) else str(name),
        "label": label or (str(name) if (name and not is_unresolved(name)) else logical_id),
        "source_type": source_type,
        "props": props,
        "tags": tags,
        "flags": flags,
    }


def _empty_inventory(fmt: str, paths: list[str]) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "source": {"format": fmt, "paths": paths},
        "regions": [],
        "resources": [],
        "relations": [],
        "routes": [],
        "existing_alarms": [],
        "observability": obs.empty(),
        "unsupported": [],
        "read": {"total": 0, "wiring": 0, "no_metrics": 0, "observability": 0},
        "conventions_raw": conv.new_raw(),
        "warnings": [],
    }


# ---------------------------------------------------------------------------
# CloudFormation / CDK reader
# ---------------------------------------------------------------------------


class _CfnLoader(yaml.SafeLoader):
    pass


def _cfn_tag(loader: yaml.SafeLoader, tag_suffix: str, node: yaml.Node) -> dict:
    name = "Ref" if tag_suffix == "Ref" else f"Fn::{tag_suffix}"
    if isinstance(node, yaml.ScalarNode):
        value: Any = loader.construct_scalar(node)
        if tag_suffix == "GetAtt":
            value = value.split(".", 1)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node, deep=True)
    else:
        value = loader.construct_mapping(node, deep=True)
    return {name: value}


_CfnLoader.add_multi_constructor("!", _cfn_tag)


def load_cfn_file(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    return yaml.load(text, Loader=_CfnLoader)  # noqa: S506 - SafeLoader subclass


class _CfnResolver:
    """Resolve intrinsic functions offline, using parameter defaults only."""

    def __init__(self, template: dict, overrides: dict | None = None):
        self.params = {}
        for pname, pdef in (template.get("Parameters") or {}).items():
            if overrides and pname in overrides:
                self.params[pname] = overrides[pname]
            elif isinstance(pdef, dict) and "Default" in pdef:
                self.params[pname] = pdef["Default"]
        self.resources = template.get("Resources") or {}
        self.name_props: dict[str, str] = {}

    def resolve(self, value: Any) -> Any:
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        if isinstance(value, list):
            return [self.resolve(v) for v in value]
        if not isinstance(value, dict):
            return value
        if len(value) != 1:
            return {k: self.resolve(v) for k, v in value.items()}
        ((fn, arg),) = value.items()
        if fn == "Ref":
            if arg in self.params:
                return self.params[arg]
            if isinstance(arg, str) and arg.startswith("AWS::"):
                return unresolved(arg)
            if arg in self.resources:
                return unresolved(f"ref:{arg}")
            return unresolved(f"ref:{arg}")
        if fn == "Fn::Sub":
            template, variables = (arg, {}) if isinstance(arg, str) else (arg[0], arg[1] if len(arg) > 1 else {})

            def sub(m: re.Match) -> str:
                key = m.group(1)
                if key in variables:
                    v = self.resolve(variables[key])
                elif key in self.params:
                    v = self.params[key]
                else:
                    return m.group(0)
                return str(v) if not is_unresolved(v) else m.group(0)

            out = re.sub(r"\$\{([^}!]+)\}", sub, template)
            return unresolved(f"sub:{out}") if "${" in out else out
        if fn == "Fn::Join":
            sep, parts = arg
            parts = self.resolve(parts)
            if isinstance(parts, list) and all(isinstance(p, (str, int)) and not is_unresolved(p) for p in parts):
                return sep.join(str(p) for p in parts)
            return unresolved("join")
        if fn == "Fn::GetAtt":
            target = arg if isinstance(arg, list) else str(arg).split(".", 1)
            return unresolved(f"getatt:{target[0]}.{target[1] if len(target) > 1 else ''}")
        if fn == "Fn::If":
            return unresolved("condition")
        if fn == "Fn::Select":
            idx, lst = arg
            lst = self.resolve(lst)
            if isinstance(lst, list) and isinstance(idx, int) and idx < len(lst):
                return lst[idx]
            return unresolved("select")
        return unresolved(fn)


def _silent_because(listed: Any, enabled: Any) -> list[str]:
    """Why an alarm notifies nobody; empty when it does notify."""
    off = str(enabled).lower() == "false"  # CloudFormation allows the text "false"
    return ([] if listed else ["no_actions"]) + (["actions_disabled"] if off else [])


def _cfn_alarm_actions(lid: str, props: dict, inv: dict, r: _CfnResolver) -> list:
    """The alarm actions left once parameters are resolved: an empty parameter or AWS::NoValue is no action."""
    actions = r.resolve(props.get("AlarmActions"))
    actions = actions if isinstance(actions, list) else [actions]
    if unresolved("condition") in [*actions, r.resolve(props.get("ActionsEnabled"))]:
        inv["warnings"].append(f"{lid}: whether this alarm notifies anyone depends on a condition; it is counted as notifying, so check it")
    return [a for a in actions if a not in (None, "", unresolved("AWS::NoValue"))]


def _cfn_rule_text(value: Any, r: _CfnResolver) -> str:
    """A composite alarm's rule as text, with alarms named by reference left in as ${LogicalId}."""
    if isinstance(value, dict) and len(value) == 1:
        ((fn, arg),) = value.items()
        if fn == "Fn::Join" and isinstance(arg, list) and len(arg) == 2 and isinstance(arg[1], list):
            return str(arg[0]).join(_cfn_rule_text(v, r) for v in arg[1])
        if fn == "Fn::GetAtt" or (fn == "Ref" and arg in r.resources):
            return "".join(f"${{{lid}}}" for lid in _refs_in(value))
    text = str(r.resolve(value))
    return text[len("<unresolved:sub:") : -1] if text.startswith("<unresolved:sub:") else text


def _refs_in(value: Any) -> set[str]:
    """Logical IDs referenced anywhere inside a CloudFormation value."""
    found: set[str] = set()
    if isinstance(value, dict):
        if len(value) == 1:
            ((fn, arg),) = value.items()
            if fn == "Ref" and isinstance(arg, str) and not arg.startswith("AWS::"):
                found.add(arg)
            elif fn == "Fn::GetAtt":
                target = arg if isinstance(arg, list) else str(arg).split(".", 1)
                found.add(target[0])
            elif fn == "Fn::Sub":
                tpl = arg if isinstance(arg, str) else arg[0]
                found.update(m.split(".")[0] for m in re.findall(r"\$\{([^}!]+)\}", tpl) if not m.startswith("AWS::"))
                if isinstance(arg, list) and len(arg) > 1:
                    found |= _refs_in(arg[1])
        for v in value.values():
            found |= _refs_in(v)
    elif isinstance(value, list):
        for v in value:
            found |= _refs_in(v)
    return found


CFN_NAME_PROP = {
    "lambda_function": "FunctionName",
    "sqs_queue": "QueueName",
    "dynamodb_table": "TableName",
    "rds_instance": "DBInstanceIdentifier",
    "rds_cluster": "DBClusterIdentifier",
    "load_balancer": "Name",
    "target_group": "Name",
    "ecs_service": "ServiceName",
    "ecs_cluster": "ClusterName",
    "autoscaling_group": "AutoScalingGroupName",
    "apigw_rest_api": "Name",
    "apigw_stage": "StageName",
    "apigw_v2_api": "Name",
    "event_rule": "Name",
    "schedule": "Name",
    "sns_topic": "TopicName",
    "state_machine": "StateMachineName",
    "eks_cluster": "Name",
    "eks_node_group": "NodegroupName",
    "rds_global_cluster": "GlobalClusterIdentifier",
    "waf_web_acl": "Name",
    "acm_certificate": "DomainName",
}


def _cfn_tags(props: dict, resolver: _CfnResolver) -> dict:
    tags = props.get("Tags")
    out: dict[str, str] = {}
    if isinstance(tags, list):
        for t in tags:
            if isinstance(t, dict) and "Key" in t:
                out[str(t["Key"])] = str(resolver.resolve(t.get("Value")))
    elif isinstance(tags, dict):
        out = {str(k): str(resolver.resolve(v)) for k, v in tags.items()}
    return out


def read_cloudformation(paths: list[Path], fmt: str = "cloudformation", parameters: dict | None = None) -> dict:
    inv = _empty_inventory(fmt, [str(p) for p in paths])
    for path in paths:
        template = load_cfn_file(path)
        if not isinstance(template, dict) or "Resources" not in template:
            inv["warnings"].append(f"{path}: no Resources section, skipped")
            continue
        if "Transform" in template and "AWS::Serverless" in json.dumps(template.get("Transform")):
            inv["warnings"].append(
                f"{path}: SAM transform found; SAM resources are read directly and implicit "
                "resources (APIs, permissions) may be missing. Prefer `sam build` output or "
                "`aws cloudformation` processed templates for full fidelity."
            )
        if "Datadog" in json.dumps(template.get("Transform") or ""):
            obs.signal(inv, "tool", "Datadog", "", "DatadogServerless transform", tool="Datadog")
        _read_cfn_template(template, inv, parameters)
    return _finish(inv)


def _read_cfn_template(template: dict, inv: dict, parameters: dict | None) -> None:
    r = _CfnResolver(template, parameters)
    resources = template.get("Resources") or {}
    by_id: dict[str, dict] = {}

    for lid, res in resources.items():
        rtype = res.get("Type", "")
        props = res.get("Properties") or {}
        _cfn_observability(lid, rtype, props, r, inv)
        if rtype == "AWS::CloudWatch::CompositeAlarm":
            inv.setdefault("_composites", []).append(
                {
                    "id": lid,
                    "name": r.resolve(props.get("AlarmName")),
                    "rule": _cfn_rule_text(props.get("AlarmRule"), r),
                    "notifies": not _silent_because(_cfn_alarm_actions(lid, props, inv, r), r.resolve(props.get("ActionsEnabled"))),
                }
            )
        inv["read"]["total"] += 1
        if rtype in obs.CFN_OBS_TYPES or rtype.startswith(tuple(obs.CFN_TOOL_PREFIXES)):
            inv["read"]["observability"] += 1
            continue
        if rtype in CFN_KINDS:
            kind = CFN_KINDS[rtype]
            name = r.resolve(props.get(CFN_NAME_PROP.get(kind, "Name")))
            nprops = _cfn_props(kind, props, r, resources)
            if kind == "load_balancer" and nprops.get("lb_type") != "application":
                kind = "network_load_balancer" if nprops.get("lb_type") == "network" else kind
            item = _resource(kind, lid, rtype, name, nprops, _cfn_tags(props, r))
            inv["conventions_raw"]["names"].append(
                {"name": name if isinstance(name, str) else None, "lead": conv.cfn_lead(props.get(CFN_NAME_PROP.get(kind, "Name")))}
            )
            if isinstance(props.get("Tags"), list):
                inv["conventions_raw"]["tags"].append(
                    {"raw": True, "tags": {str(t["Key"]): t.get("Value") for t in props["Tags"] if isinstance(t, dict) and "Key" in t}}
                )
            if kind == "lambda_function" and rtype == "AWS::Serverless::Function":
                _sam_events(lid, props, inv, r)
            inv["resources"].append(item)
            by_id[lid] = item
        elif rtype in CFN_HELPERS:
            inv["read"]["wiring"] += 1
        elif rtype.startswith(IGNORED_PREFIXES):
            inv["read"]["no_metrics"] += 1
        else:
            inv["unsupported"].append({"id": lid, "source_type": rtype})

    def kind_of(lid: str) -> str | None:
        return by_id[lid]["kind"] if lid in by_id else None

    for lid, res in resources.items():
        rtype = res.get("Type", "")
        props = res.get("Properties") or {}
        if rtype == "AWS::SQS::Queue":
            rp = props.get("RedrivePolicy") or {}
            for ref in _refs_in(rp.get("deadLetterTargetArn")) if isinstance(rp, dict) else []:
                _rel(inv, lid, "dead_letter_queue", ref)
        elif rtype == "AWS::Lambda::EventSourceMapping":
            fn = _first(_refs_in(props.get("FunctionName")))
            src = _first(_refs_in(props.get("EventSourceArn")))
            if fn and src:
                _rel(inv, src, "triggers", fn, mode="poll")
        elif rtype == "AWS::SNS::Subscription":
            topic = _first(_refs_in(props.get("TopicArn")))
            ep = _first(_refs_in(props.get("Endpoint")))
            if topic and ep:
                _rel(inv, topic, "triggers", ep, mode="async")
        elif rtype == "AWS::SNS::Topic":
            for sub in props.get("Subscription") or []:
                ep = _first(_refs_in(sub.get("Endpoint")))
                if ep:
                    _rel(inv, lid, "triggers", ep, mode="async")
        elif rtype == "AWS::Events::Rule":
            for t in props.get("Targets") or []:
                tgt = _first(_refs_in(t.get("Arn")))
                if tgt:
                    _rel(inv, lid, "triggers", tgt, mode="async")
        elif rtype == "AWS::Scheduler::Schedule":
            tgt = _first(_refs_in((props.get("Target") or {}).get("Arn")))
            if tgt:
                _rel(inv, lid, "triggers", tgt, mode="async")
        elif rtype == "AWS::ApiGatewayV2::Route":
            api = _first(_refs_in(props.get("ApiId")))
            key = r.resolve(props.get("RouteKey"))
            integ = _first(_refs_in(props.get("Target")))
            target = None
            if integ and integ in resources:
                target = _first(_refs_in((resources[integ].get("Properties") or {}).get("IntegrationUri")))
            if api and isinstance(key, str) and not is_unresolved(key):
                method, _, rpath = key.partition(" ")
                _route(inv, api, method or "ANY", rpath or "/", target)
        elif rtype == "AWS::ApiGateway::Method":
            api = _first(_refs_in(props.get("RestApiId")))
            method = r.resolve(props.get("HttpMethod"))
            rpath = _cfn_rest_path(props.get("ResourceId"), resources, r)
            target = _first(_refs_in((props.get("Integration") or {}).get("Uri")) - {api})
            if api and method:
                _route(inv, api, str(method), rpath, target)
        elif rtype == "AWS::ApiGateway::Stage":
            api = _first(_refs_in(props.get("RestApiId")))
            if api:
                _rel(inv, lid, "stage_of", api)
        elif rtype == "AWS::ApiGatewayV2::Stage":
            api = _first(_refs_in(props.get("ApiId")))
            if api:
                _rel(inv, lid, "stage_of", api)
        elif rtype == "AWS::ECS::Service":
            cl = _first(_refs_in(props.get("Cluster")))
            if cl:
                _rel(inv, lid, "runs_on", cl)
            for lb in props.get("LoadBalancers") or []:
                tg = _first(_refs_in(lb.get("TargetGroupArn")))
                if tg:
                    _rel(inv, tg, "routes_to", lid)
        elif rtype == "AWS::ElasticLoadBalancingV2::Listener":
            lb = _first(_refs_in(props.get("LoadBalancerArn")))
            for act in props.get("DefaultActions") or []:
                tg = _first(_refs_in(act.get("TargetGroupArn")))
                if lb and tg:
                    _rel(inv, lb, "routes_to", tg)
        elif rtype == "AWS::ElasticLoadBalancingV2::ListenerRule":
            listener = _first(_refs_in(props.get("ListenerArn")))
            lb = None
            if listener and listener in resources:
                lb = _first(_refs_in((resources[listener].get("Properties") or {}).get("LoadBalancerArn")))
            for act in props.get("Actions") or []:
                tg = _first(_refs_in(act.get("TargetGroupArn")))
                if lb and tg:
                    _rel(inv, lb, "routes_to", tg)
        elif rtype == "AWS::ElasticLoadBalancingV2::TargetGroup":
            for t in props.get("Targets") or []:
                tid = _first(_refs_in(t.get("Id")))
                if tid:
                    _rel(inv, lid, "routes_to", tid)
        elif rtype == "AWS::AutoScaling::AutoScalingGroup":
            for tg in props.get("TargetGroupARNs") or []:
                t = _first(_refs_in(tg))
                if t:
                    _rel(inv, t, "routes_to", lid)
        elif rtype == "AWS::ApplicationAutoScaling::ScalableTarget":
            for target in sorted(_refs_in(props.get("ResourceId"))):
                _rel(inv, lid, "scales", target)
        elif rtype == "AWS::RDS::DBInstance":
            cl = _first(_refs_in(props.get("DBClusterIdentifier")))
            if cl:
                _rel(inv, lid, "member_of", cl)
        elif rtype == "AWS::RDS::DBCluster":
            gc = _first(_refs_in(props.get("GlobalClusterIdentifier")))
            if gc:
                _rel(inv, lid, "member_of", gc)
        elif rtype == "AWS::EKS::Nodegroup":
            cl = _first(_refs_in(props.get("ClusterName")))
            if cl:
                _rel(inv, lid, "member_of", cl)
        elif rtype == "AWS::WAFv2::WebACLAssociation":
            acl, target = _first(_refs_in(props.get("WebACLArn"))), _first(_refs_in(props.get("ResourceArn")))
            if acl and target:
                _rel(inv, acl, "protects", target)
        elif rtype == "AWS::EKS::Addon":
            name = r.resolve(props.get("ClusterName"))
            inv.setdefault("_eks_addons", []).append(
                {
                    "cluster": _first(_refs_in(props.get("ClusterName"))),
                    "cluster_name": None if is_unresolved(name) else name,
                    "addon": r.resolve(props.get("AddonName")),
                }
            )
        elif rtype == "AWS::Lambda::EventInvokeConfig":
            fn = _first(_refs_in(props.get("FunctionName")))
            if fn:
                _rel(inv, fn, "async_config", fn)
        elif rtype == "AWS::CloudWatch::Alarm":
            silent = _silent_because(_cfn_alarm_actions(lid, props, inv, r), r.resolve(props.get("ActionsEnabled")))
            inv["existing_alarms"].append(
                {
                    "id": lid,
                    "name": r.resolve(props.get("AlarmName")),
                    "namespace": r.resolve(props.get("Namespace")),
                    "metric": r.resolve(props.get("MetricName")),
                    "targets": sorted(_refs_in(props.get("Dimensions")) | _refs_in(props.get("Metrics"))),
                    "stat": r.resolve(props.get("Statistic") or props.get("ExtendedStatistic")),
                    "threshold": _num_or_none(r.resolve(props.get("Threshold"))),
                    "comparison": r.resolve(props.get("ComparisonOperator")),
                    "has_actions": not silent,
                    "silent_because": silent,
                }
            )


def _sam_events(lid: str, props: dict, inv: dict, r: _CfnResolver) -> None:
    for _ename, ev in (props.get("Events") or {}).items():
        etype = ev.get("Type")
        eprops = ev.get("Properties") or {}
        if etype in ("Schedule", "ScheduleV2"):
            inv["warnings"].append(f"{lid}: SAM {etype} event implies a scheduled job")
            rule_id = f"{lid}{_ename}"
            inv["resources"].append(
                _resource(
                    "event_rule",
                    rule_id,
                    f"SAM::{etype}",
                    None,
                    {"schedule": r.resolve(eprops.get("Schedule") or eprops.get("ScheduleExpression"))},
                    {},
                )
            )
            _rel(inv, rule_id, "triggers", lid, mode="async")
        elif etype == "SQS":
            q = _first(_refs_in(eprops.get("Queue")))
            if q:
                _rel(inv, q, "triggers", lid, mode="poll")
        elif etype in ("Api", "HttpApi"):
            api = _first(_refs_in(eprops.get("RestApiId") or eprops.get("ApiId"))) or (
                "ServerlessRestApi" if etype == "Api" else "ServerlessHttpApi"
            )
            _route(inv, api, str(eprops.get("Method", "ANY")).upper(), str(eprops.get("Path", "/")), lid)
        elif etype in ("SNS", "EventBridgeRule", "S3", "CloudWatchEvent"):
            _rel(inv, f"{lid}{_ename}", "triggers", lid, mode="async")


def _cfn_rest_path(resource_ref: Any, resources: dict, r: _CfnResolver) -> str:
    parts: list[str] = []
    ref = _first(_refs_in(resource_ref))
    guard = 0
    while ref and ref in resources and resources[ref].get("Type") == "AWS::ApiGateway::Resource" and guard < 20:
        p = resources[ref].get("Properties") or {}
        parts.append(str(r.resolve(p.get("PathPart"))))
        ref = _first(_refs_in(p.get("ParentId")))
        guard += 1
    return "/" + "/".join(reversed(parts))


def _cfn_props(kind: str, props: dict, r: _CfnResolver, resources: dict) -> dict:
    g = lambda k, d=None: r.resolve(props.get(k, d))  # noqa: E731
    if kind == "lambda_function":
        return {
            "runtime": g("Runtime"),
            "timeout_s": g("Timeout", 3),
            "memory_mb": g("MemorySize", 128),
            "reserved_concurrency": g("ReservedConcurrentExecutions"),
            "has_dlq": bool(props.get("DeadLetterConfig")),
            "tracing": "Active" in (g("Tracing"), g_in(props, "TracingConfig", "Mode", r)),
        }
    if kind == "sqs_queue":
        return {
            "fifo": bool(g("FifoQueue", False)),
            "visibility_timeout_s": g("VisibilityTimeout", 30),
            "retention_s": g("MessageRetentionPeriod", 345600),
        }
    if kind == "dynamodb_table":
        billing = g("BillingMode", "PROVISIONED")
        return {
            "billing_mode": "PAY_PER_REQUEST" if billing == "PAY_PER_REQUEST" else "PROVISIONED",
            "stream": bool(props.get("StreamSpecification")),
        }
    if kind == "rds_instance":
        return {
            "engine": g("Engine"),
            "multi_az": bool(g("MultiAZ", False)),
            "instance_class": g("DBInstanceClass"),
            "allocated_storage_gb": _num(g("AllocatedStorage")),
            "cluster_member": bool(props.get("DBClusterIdentifier")),
            "replica": bool(props.get("SourceDBInstanceIdentifier")),
        }
    if kind == "rds_cluster":
        return {"engine": g("Engine"), "multi_az": True, "global_member": bool(props.get("GlobalClusterIdentifier"))}
    if kind == "rds_global_cluster":
        return {"engine": g("Engine")}
    if kind == "nat_gateway":
        return {"connectivity": g("ConnectivityType", "public")}
    if kind == "waf_web_acl":
        return {"scope": g("Scope", "REGIONAL"), "metric_name": g_in(props, "VisibilityConfig", "MetricName", r)}
    if kind == "eks_cluster":
        return {"container_insights": False}  # set in _finish from the add-ons
    if kind == "eks_node_group":
        return {"min": _num(g_in(props, "ScalingConfig", "MinSize", r)), "max": _num(g_in(props, "ScalingConfig", "MaxSize", r))}
    if kind == "route53_health_check":
        return {
            "check_type": g_in(props, "HealthCheckConfig", "Type", r),
            "fqdn": g_in(props, "HealthCheckConfig", "FullyQualifiedDomainName", r),
        }
    if kind == "load_balancer":
        return {"lb_type": g("Type", "application"), "scheme": g("Scheme", "internet-facing")}
    if kind == "target_group":
        return {"protocol": g("Protocol"), "target_type": g("TargetType", "instance")}
    if kind == "ecs_service":
        return {"launch_type": g("LaunchType"), "desired_count": g("DesiredCount", 1)}
    if kind == "autoscaling_group":
        return {"min": _num(g("MinSize")), "max": _num(g("MaxSize"))}
    if kind == "apigw_v2_api":
        return {"protocol": g("ProtocolType", "HTTP")}
    if kind == "schedule":
        return {"schedule": g("ScheduleExpression"), "group": g("GroupName", "default")}
    if kind == "event_rule":
        return {"schedule": g("ScheduleExpression")}
    if kind == "apigw_stage":
        return {
            "access_logs": bool(props.get("AccessLogSetting") or props.get("AccessLogSettings")),
            "tracing": bool(g("TracingEnabled", False)),
        }
    if kind == "ecs_cluster":
        settings = props.get("ClusterSettings") or []
        on = any(
            isinstance(x, dict) and x.get("Name") == "containerInsights" and r.resolve(x.get("Value")) in ("enabled", "enhanced")
            for x in settings
        )
        return {"container_insights": on}
    if kind == "sns_topic":
        return {"fifo": bool(g("FifoTopic", False))}
    return {}


def g_in(props: dict, outer: str, inner: str, r: _CfnResolver) -> Any:
    block = props.get(outer)
    return r.resolve(block.get(inner)) if isinstance(block, dict) else None


def _num_or_none(v: Any) -> Any:
    try:
        return float(v) if "." in str(v) else int(v)
    except (TypeError, ValueError):
        return None


def _cfn_observability(lid: str, rtype: str, props: dict, r: _CfnResolver, inv: dict) -> None:
    """Record observability the template already defines (see observability.py)."""
    o = inv["observability"]
    if rtype in obs.CFN_NATIVE:
        sig, label = obs.CFN_NATIVE[rtype]
        if sig == "dashboard":
            name = r.resolve(props.get("DashboardName"))
            o["dashboards"].append(
                {
                    "id": lid,
                    "name": None if is_unresolved(name) else name,
                    "widgets": obs.dashboard_widgets(r.resolve(props.get("DashboardBody"))),
                }
            )
        obs.signal(inv, sig, label, "", rtype)
    for prefix, tool in obs.CFN_TOOL_PREFIXES.items():
        if rtype.startswith(prefix):
            obs.signal(inv, "tool", tool, "", rtype, tool=tool)
    if rtype == "AWS::Logs::LogGroup":
        name = r.resolve(props.get("LogGroupName"))
        o["log_groups"].append(
            {
                "id": lid,
                "name": None if (name is None or is_unresolved(name)) else name,
                "retention_days": _num_or_none(r.resolve(props.get("RetentionInDays"))),
            }
        )
    elif rtype == "AWS::ECS::TaskDefinition":
        obs.container_tools(inv, "", [c for c in props.get("ContainerDefinitions") or [] if isinstance(c, dict)])
    elif rtype in ("AWS::Lambda::Function", "AWS::Serverless::Function"):
        env = (props.get("Environment") or {}).get("Variables") if isinstance(props.get("Environment"), dict) else None
        obs.lambda_tools(inv, lid, r.resolve(props.get("FunctionName")), [r.resolve(x) for x in props.get("Layers") or []], env)
        mode = props.get("Tracing") if rtype == "AWS::Serverless::Function" else (props.get("TracingConfig") or {}).get("Mode")
        if r.resolve(mode) == "Active":
            obs.signal(inv, "tracing", "X-Ray tracing", lid, "Lambda tracing Active")
    elif rtype == "AWS::ApiGateway::Stage" and r.resolve(props.get("TracingEnabled")) is True:
        obs.signal(inv, "tracing", "X-Ray tracing", "", "API Gateway stage tracing")
    elif rtype == "AWS::ECS::Cluster":
        for x in props.get("ClusterSettings") or []:
            if isinstance(x, dict) and x.get("Name") == "containerInsights" and r.resolve(x.get("Value")) in ("enabled", "enhanced"):
                obs.signal(inv, "container_insights", "ECS Container Insights", lid, "cluster setting containerInsights")


# ---------------------------------------------------------------------------
# Terraform / OpenTofu plan JSON reader
# ---------------------------------------------------------------------------

TF_NAME_ATTR = {
    "lambda_function": "function_name",
    "sqs_queue": "name",
    "dynamodb_table": "name",
    "rds_instance": "identifier",
    "rds_cluster": "cluster_identifier",
    "load_balancer": "name",
    "target_group": "name",
    "ecs_service": "name",
    "ecs_cluster": "name",
    "autoscaling_group": "name",
    "apigw_rest_api": "name",
    "apigw_stage": "stage_name",
    "apigw_v2_api": "name",
    "event_rule": "name",
    "schedule": "name",
    "sns_topic": "name",
    "state_machine": "name",
    "eks_cluster": "name",
    "eks_node_group": "node_group_name",
    "rds_global_cluster": "global_cluster_identifier",
    "waf_web_acl": "name",
    "acm_certificate": "domain_name",
}


def _strip_index(address: str) -> str:
    return re.sub(r"\[[^\]]*\]", "", address)


def _tf_planned(module: dict) -> list[dict]:
    out = list(module.get("resources") or [])
    for child in module.get("child_modules") or []:
        out.extend(_tf_planned(child))
    return out


def _tf_config(module: dict, prefix: str = "") -> dict[str, dict]:
    out: dict[str, dict] = {}
    for res in module.get("resources") or []:
        out[prefix + res["address"]] = res
    for name, call in (module.get("module_calls") or {}).items():
        out.update(_tf_config(call.get("module") or {}, f"{prefix}module.{name}."))
    return out


def _tf_refs(expr: Any, prefix: str) -> set[str]:
    """Resource addresses (without attribute) referenced by a config expression."""
    found: set[str] = set()
    if isinstance(expr, dict):
        for ref in expr.get("references") or []:
            if ref.startswith(_ABS):  # absolute address recovered from state values (see _tf_state_as_plan)
                found.add(ref[len(_ABS) :])
                continue
            parts = ref.split(".")
            # aws_sqs_queue.dlq.arn -> aws_sqs_queue.dlq ; module refs are skipped
            if parts and parts[0].startswith("aws_") and len(parts) >= 2:
                found.add(prefix + ".".join(parts[:2]))
        for k, v in expr.items():
            if k != "references":
                found |= _tf_refs(v, prefix)
    elif isinstance(expr, list):
        for v in expr:
            found |= _tf_refs(v, prefix)
    return found


def _tf_prefix(address: str) -> str:
    m = re.match(r"^((?:module\.[^.]+\.)*)", _strip_index(address))
    return m.group(1) if m else ""


_ABS = "@abs:"
_ARN_REGION = re.compile(r"arn:aws[a-z-]*:[a-z0-9-]+:([a-z]{2}(?:-[a-z]+)+-\d):")


def _is_state(doc: Any) -> bool:
    return isinstance(doc, dict) and "planned_values" not in doc and isinstance((doc.get("values") or {}).get("root_module"), dict)


def _tf_state_as_plan(state: dict, inv: dict, path: Path) -> dict:
    """Turn `terraform show -json` of a state into the plan shape the reader expects.

    A state has values but no configuration, so relations cannot come from config references.
    They are recovered by matching values instead: an attribute that holds another resource's
    ARN, name, URL or long ID (also inside JSON strings such as a redrive policy) refers to it.
    Unlike a plan, this also finds references across modules. Region comes from the ARNs.
    """
    root = state["values"]["root_module"]
    resources = [r for r in _tf_planned(root) if r.get("mode", "managed") == "managed"]
    exact: dict[str, set[str]] = {}
    arns: dict[str, str] = {}
    for r in resources:
        v = r.get("values") or {}
        addr = _strip_index(r["address"])
        for key in ("arn", "arn_suffix", "name", "identifier", "url", "id", "invoke_arn", "function_name", "bucket"):
            x = v.get(key)
            if isinstance(x, str) and len(x) >= 4:
                exact.setdefault(x, set()).add(addr)
                if x.startswith("arn:"):
                    arns[x] = addr
                    m = _ARN_REGION.match(x)
                    if m and m.group(1) not in inv["regions"]:
                        inv["regions"].append(m.group(1))

    def refs(value: Any, own: str) -> set[str]:
        out: set[str] = set()
        if isinstance(value, dict):
            for x in value.values():
                out |= refs(x, own)
        elif isinstance(value, list):
            for x in value:
                out |= refs(x, own)
        elif isinstance(value, str):
            hit = exact.get(value, set()) - {own}
            if len(hit) == 1:  # an ambiguous name or ID is not a reference
                out |= hit
            elif "arn:" in value and value not in arns:  # ARN inside a JSON string or a longer value
                out |= {a for arn, a in arns.items() if arn in value}
            elif not hit and "/" in value and not value.startswith("arn:"):  # e.g. service/<cluster>/<service>
                for part in value.split("/"):
                    if len(exact.get(part, set()) - {own}) == 1:
                        out |= exact[part] - {own}
        out.discard(own)
        return out

    config: dict[str, dict] = {}
    for r in resources:
        addr = _strip_index(r["address"])
        exprs = {}
        for attr, value in (r.get("values") or {}).items():
            found = refs(value, addr)
            if found:
                exprs[attr] = {"references": sorted(_ABS + f for f in found)}
        config.setdefault(addr, {"address": addr, "expressions": exprs})
    inv["warnings"].append(
        f"{path}: read from a Terraform state, not a plan: relations are matched by value, and resources not yet applied are missing"
    )
    return {"planned_values": state["values"], "_state_config": config}


def _read_tf_file(path: Path, inv: dict) -> None:
    plan = json.loads(path.read_text(encoding="utf-8"))
    if _is_state(plan):
        plan = _tf_state_as_plan(plan, inv, path)
    elif "planned_values" not in plan:
        raise ValueError(
            f"{path}: neither a plan JSON nor a state JSON. Run `terraform show -json > state.json` (reads the current "
            "state, no plan needed) or `terraform plan -out plan.out && terraform show -json plan.out > plan.json` "
            "(or the same with `tofu`; with Terragrunt run the same commands through `terragrunt` inside each unit). "
            "HCL is never parsed directly."
        )
    _read_tf_plan(plan, inv)


_GENERIC_STEMS = {"plan", "state", "tfplan", "tfstate", "terraform", "terraform.tfstate", "show", "out", "plan.out"}
_TERRAGRUNT_FILES = ("terragrunt.hcl", "root.hcl", "terragrunt.stack.hcl")


def looks_like_terragrunt(path: Path) -> bool:
    """True when the JSON sits in a Terragrunt unit. Only file existence is checked; the HCL is never read."""
    p = path.resolve()
    if ".terragrunt-cache" in p.parts:
        return True
    return any((d / f).exists() for d in list(p.parents)[:6] for f in _TERRAGRUNT_FILES)


def _unit_names(paths: list[Path], explicit: dict[Path, str]) -> list[str]:
    import os

    resolved = [p.resolve() for p in paths]
    common = Path(os.path.commonpath([str(p.parent) for p in resolved])) if resolved else Path(".")
    names = []
    for p, rp in zip(paths, resolved, strict=True):
        if p in explicit:
            names.append(explicit[p])
            continue
        rel = rp.parent.relative_to(common).parts
        names.append("/".join(rel) if rel else p.stem)
    seen: dict[str, int] = {}
    out = []
    for n in names:
        seen[n] = seen.get(n, 0) + 1
        out.append(n if seen[n] == 1 else f"{n}-{seen[n]}")
    return out


def _qualify(sub: dict, unit: str) -> None:
    """Prefix every id of one Terragrunt unit, so `aws_lb.main` in two units stay two resources."""

    def q(i: Any) -> Any:
        return f"{unit}:{i}" if isinstance(i, str) and i else i

    for r in sub["resources"]:
        r["id"] = q(r["id"])
        r["unit"] = unit
        for key in ("polls", "target_groups"):
            if key in r["props"]:
                r["props"][key] = [q(x) for x in r["props"][key]]
    for rel in sub["relations"]:
        rel["from"], rel["to"] = q(rel["from"]), q(rel["to"])
    for route in sub["routes"]:
        route["api"], route["target"] = q(route["api"]), q(route.get("target"))
    for a in sub["existing_alarms"]:
        a["id"] = q(a["id"])
        a["targets"] = [q(t) for t in a.get("targets") or []]
    o = sub["observability"]
    for d in o["dashboards"]:
        d["id"] = q(d["id"])
    for lg in o["log_groups"]:
        lg["id"] = q(lg["id"])
    for sg in o["signals"]:
        if sg.get("where"):
            sg["where"] = q(sg["where"])
    for u in sub["unsupported"]:
        u["id"] = q(u["id"])


def _merge_units(inv: dict, sub: dict) -> None:
    for key in ("resources", "relations", "routes", "existing_alarms", "unsupported", "warnings"):
        inv[key].extend(sub[key])
    for key in ("dashboards", "log_groups", "signals"):
        inv["observability"][key].extend(sub["observability"][key])
    for k, v in sub["read"].items():
        inv["read"][k] += v
    for region in sub["regions"]:
        if region not in inv["regions"]:
            inv["regions"].append(region)
    conv.merge_raw(inv["conventions_raw"], sub["conventions_raw"])


def read_terraform_plan(paths: list[Path], fmt: str = "terraform", units: dict[Path, str] | None = None, layout: str | None = None) -> dict:
    inv = _empty_inventory(fmt, [str(p) for p in paths])
    terragrunt = layout == "terragrunt" or (layout is None and any(looks_like_terragrunt(p) for p in paths))
    if terragrunt:
        inv["source"]["layout"] = "terragrunt"
    if len(paths) == 1:
        _read_tf_file(paths[0], inv)
        return _finish(inv)
    # Several plans or states are several root modules (Terragrunt units, workspaces, regions): read each on
    # its own, because their addresses overlap, then merge under a unit name.
    names = _unit_names(paths, units or {})
    inv["source"]["units"] = names
    inv["source"].setdefault("layout", "terraform-units")
    for path, unit in zip(paths, names, strict=True):
        sub = _empty_inventory(fmt, [str(path)])
        _read_tf_file(path, sub)
        _finish(sub)
        _qualify(sub, unit)
        _merge_units(inv, sub)
    envs = set()
    for item in inv["resources"]:
        if item.get("env"):
            envs.add(item["env"])
    inv["environments"] = sorted(envs)
    inv["resources"].sort(key=lambda r: (r["kind"], r["label"], r["id"]))
    inv["routes"].sort(key=lambda r: (r["api"], r["path"], r["method"]))
    inv["unresolved"] = sorted({f"{r['label']}: {f}" for r in inv["resources"] for f in r["flags"] if f.endswith("_unresolved")})
    if inv["regions"] and len(inv["regions"]) > 1:
        inv["warnings"].append(
            f"{len(names)} units cover {len(inv['regions'])} regions ({', '.join(inv['regions'])}); relations between units "
            "(Terragrunt `dependency` outputs) are not in a plan, so they are not linked"
        )
    return inv


def _read_tf_plan(plan: dict, inv: dict) -> None:
    config = plan.get("_state_config") or _tf_config((plan.get("configuration") or {}).get("root_module") or {})
    unknown_by_addr = {}
    for rc in plan.get("resource_changes") or []:
        unknown_by_addr[rc["address"]] = (rc.get("change") or {}).get("after_unknown") or {}
        if "delete" in ((rc.get("change") or {}).get("actions") or []) and "create" not in rc["change"]["actions"]:
            inv["warnings"].append(f"{rc['address']}: planned for deletion; left out of the inventory")
    deleted = {rc["address"] for rc in plan.get("resource_changes") or [] if (rc.get("change") or {}).get("actions") == ["delete"]}

    providers = ((plan.get("configuration") or {}).get("provider_config")) or {}
    variables = plan.get("variables") or {}
    raw = inv["conventions_raw"]
    raw["variables"] = sorted(
        set(raw["variables"]) | set((((plan.get("configuration") or {}).get("root_module") or {}).get("variables")) or {})
    )
    for vname, v in variables.items():
        if isinstance((v or {}).get("value"), str):
            raw["var_values"][vname] = v["value"]
    for _pname, p in providers.items():
        if p.get("name") == "aws" and (p.get("expressions") or {}).get("default_tags"):
            raw["default_tags"] = True
        if p.get("name") == "aws":
            expr = ((p.get("expressions") or {}).get("region")) or {}
            region = expr.get("constant_value")
            for ref in expr.get("references") or []:
                if region is None and ref.startswith("var."):
                    region = (variables.get(ref[4:]) or {}).get("value")
            if isinstance(region, str) and region not in inv["regions"]:
                inv["regions"].append(region)

    planned = [r for r in _tf_planned((plan.get("planned_values") or {}).get("root_module") or {}) if r.get("mode", "managed") == "managed"]
    if not inv["regions"]:
        # A region set from a local or a config file has no constant in the configuration. The values still
        # carry it: AWS provider v6 puts `region` on every resource, and known ARNs name it.
        seen: dict[str, int] = {}
        for res in planned:
            v = res.get("values") or {}
            found = v.get("region") if isinstance(v.get("region"), str) else None
            if not found and isinstance(v.get("arn"), str):
                m = _ARN_REGION.match(v["arn"])
                found = m.group(1) if m else None
            if found:
                seen[found] = seen.get(found, 0) + 1
        inv["regions"].extend(sorted(seen, key=lambda k: (-seen[k], k)))
    for res in planned:
        addr = res["address"]
        if addr in deleted:
            continue
        rtype = res["type"]
        values = res.get("values") or {}
        unknown = unknown_by_addr.get(addr, {})
        cfg = config.get(_strip_index(addr), {})
        prefix = _tf_prefix(addr)
        exprs = cfg.get("expressions") or {}

        def val(attr: str, default: Any = None, values: dict = values, unknown: dict = unknown) -> Any:
            if attr in values and values[attr] is not None:
                return values[attr]
            if unknown.get(attr) is True:
                return unresolved(f"known after apply:{attr}")
            return default

        _tf_observability(addr, rtype, values, inv)
        if rtype == "aws_cloudwatch_composite_alarm":
            actions = values.get("alarm_actions", exprs.get("alarm_actions"))
            inv.setdefault("_composites", []).append(
                {
                    "id": addr,
                    "name": values.get("alarm_name"),
                    "rule": values.get("alarm_rule"),
                    "refs": _tf_refs(exprs.get("alarm_rule"), prefix),
                    "notifies": not _silent_because(actions, values.get("actions_enabled")),
                }
            )
        inv["read"]["total"] += 1
        if rtype in obs.TF_OBS_TYPES or rtype.startswith(tuple(obs.TF_TOOL_PREFIXES)):
            inv["read"]["observability"] += 1
            continue
        if rtype in TF_KINDS:
            kind = TF_KINDS[rtype]
            name = val(TF_NAME_ATTR.get(kind, "name"))
            nprops = _tf_props(kind, val, values)
            if kind == "load_balancer" and nprops.get("lb_type") != "application":
                kind = "network_load_balancer" if nprops.get("lb_type") == "network" else kind
            tags = {str(k): str(v) for k, v in (values.get("tags") or {}).items()}
            if not tags:
                tags = {str(k): str(v) for k, v in (values.get("tags_all") or {}).items()}
            inv["resources"].append(_resource(kind, addr, rtype, name, nprops, tags))
            if isinstance(name, str):
                raw["names"].append({"name": name, "refs": conv.refs_of(exprs.get(TF_NAME_ATTR.get(kind, "name")))})
            if "tags" in values or "tags_all" in values:
                raw["tags"].append(
                    {"refs": conv.refs_of(exprs.get("tags")), "tags": {str(k): str(v) for k, v in (values.get("tags") or {}).items()}}
                )
            _tf_relations(rtype, addr, exprs, prefix, inv, values, val)
        elif rtype in TF_HELPERS:
            inv["read"]["wiring"] += 1
            _tf_relations(rtype, addr, exprs, prefix, inv, values, val)
        elif rtype in TF_IGNORED_TYPES or rtype.startswith(TF_IGNORED_PREFIXES) or not rtype.startswith("aws_"):
            inv["read"]["no_metrics"] += 1
        else:
            inv["unsupported"].append({"id": addr, "source_type": rtype})

    # Map config addresses (no index) to planned instance addresses for relations.
    instances: dict[str, list[str]] = {}
    for item in inv["resources"]:
        instances.setdefault(_strip_index(item["id"]), []).append(item["id"])
    fixed = []
    for rel in inv["relations"]:
        froms = (
            instances.get(_strip_index(rel["from"]), [rel["from"]]) if rel["from"] not in instances.get(rel["from"], []) else [rel["from"]]
        )
        tos = instances.get(_strip_index(rel["to"]), [rel["to"]])
        for f in froms:
            for t in tos:
                fixed.append({**rel, "from": f, "to": t})
    inv["relations"] = fixed
    for route in inv["routes"]:
        route["api"] = instances.get(_strip_index(route["api"]), [route["api"]])[0]
        if route.get("target"):
            route["target"] = instances.get(_strip_index(route["target"]), [route["target"]])[0]


def _tf_relations(rtype: str, addr: str, exprs: dict, prefix: str, inv: dict, values: dict, val) -> None:
    one = lambda attr: _first(_tf_refs(exprs.get(attr), prefix))  # noqa: E731
    if rtype == "aws_sqs_queue":
        dlq = one("redrive_policy")
        if dlq:
            _rel(inv, addr, "dead_letter_queue", dlq)
    elif rtype == "aws_lambda_event_source_mapping":
        fn, src = one("function_name"), one("event_source_arn")
        if fn and src:
            _rel(inv, src, "triggers", fn, mode="poll")
    elif rtype == "aws_sns_topic_subscription":
        topic, ep = one("topic_arn"), one("endpoint")
        if topic and ep:
            _rel(inv, topic, "triggers", ep, mode="async")
    elif rtype == "aws_cloudwatch_event_target":
        rule, tgt = one("rule"), one("arn")
        if rule and tgt:
            _rel(inv, rule, "triggers", tgt, mode="async")
    elif rtype == "aws_scheduler_schedule":
        target_block = exprs.get("target")
        tgt = _first(_tf_refs(target_block, prefix))
        if tgt:
            _rel(inv, addr, "triggers", tgt, mode="async")
    elif rtype == "aws_apigatewayv2_route":
        api = one("api_id")
        key = values.get("route_key")
        integ = one("target")
        if api and isinstance(key, str):
            method, _, rpath = key.partition(" ")
            _route(inv, api, method or "ANY", rpath or "/", integ, via_integration=True)
    elif rtype == "aws_apigatewayv2_integration":
        api, fn = one("api_id"), one("integration_uri")
        if api and fn:
            _rel(inv, addr, "integrates", fn)
    elif rtype == "aws_api_gateway_method":
        api = one("rest_api_id")
        res_ref = one("resource_id")
        method = values.get("http_method")
        if api and method:
            _route(inv, api, method, res_ref or "/", None, rest_resource=True, resource_ref=res_ref or "/")
    elif rtype == "aws_api_gateway_integration":
        fn = one("uri")
        res_ref = one("resource_id")
        if fn and values.get("http_method"):
            inv.setdefault("_tf_rest_integrations", {})[(res_ref or "/", values["http_method"].upper())] = fn
    elif rtype == "aws_api_gateway_resource":
        paths = inv.setdefault("_tf_rest_paths", {})
        paths[addr] = paths[_strip_index(addr)] = (values.get("path_part"), one("parent_id"))
    elif rtype in ("aws_api_gateway_stage", "aws_apigatewayv2_stage"):
        api = one("rest_api_id") or one("api_id")
        if api:
            _rel(inv, addr, "stage_of", api)
    elif rtype == "aws_ecs_service":
        cl = one("cluster")
        if cl:
            _rel(inv, addr, "runs_on", cl)
        for tg in _tf_refs(exprs.get("load_balancer"), prefix):
            if "target_group" in tg:
                _rel(inv, tg, "routes_to", addr)
    elif rtype in ("aws_lb_listener", "aws_lb_listener_rule"):
        lb = one("load_balancer_arn")
        if rtype == "aws_lb_listener_rule":
            inv.setdefault("_tf_listener_rules", []).append((one("listener_arn"), _tf_refs(exprs.get("action"), prefix)))
        for tg in _tf_refs(exprs.get("default_action"), prefix):
            if "target_group" in tg and lb:
                _rel(inv, lb, "routes_to", tg)
        if lb:
            inv.setdefault("_tf_listeners", {})[addr] = lb
    elif rtype == "aws_autoscaling_group":
        for tg in _tf_refs(exprs.get("target_group_arns"), prefix):
            _rel(inv, tg, "routes_to", addr)
    elif rtype == "aws_appautoscaling_target":
        for tgt in sorted(_tf_refs(exprs.get("resource_id"), prefix)):
            _rel(inv, addr, "scales", tgt)
    elif rtype in ("aws_db_instance", "aws_rds_cluster_instance"):
        cl = one("cluster_identifier")
        if cl:
            _rel(inv, addr, "member_of", cl)
    elif rtype == "aws_rds_cluster":
        gc = one("global_cluster_identifier")
        if gc:
            _rel(inv, addr, "member_of", gc)
    elif rtype == "aws_eks_node_group":
        cl = one("cluster_name")
        if cl:
            _rel(inv, addr, "member_of", cl)
    elif rtype == "aws_wafv2_web_acl_association":
        acl, target = one("web_acl_arn"), one("resource_arn")
        if acl and target:
            _rel(inv, acl, "protects", target)
    elif rtype == "aws_eks_addon":
        inv.setdefault("_eks_addons", []).append(
            {"cluster": one("cluster_name"), "cluster_name": values.get("cluster_name"), "addon": values.get("addon_name")}
        )
    elif rtype == "aws_lambda_function_event_invoke_config":
        fn = one("function_name")
        if fn:
            _rel(inv, fn, "async_config", fn)
    elif rtype == "aws_cloudwatch_metric_alarm":
        # The planned value decides. An expression alone proves nothing (the variable may be empty), so it counts
        # only when the value is not in the plan yet, such as a topic created in the same plan.
        silent = _silent_because(values.get("alarm_actions", exprs.get("alarm_actions")), values.get("actions_enabled"))
        inv["existing_alarms"].append(
            {
                "id": addr,
                "name": values.get("alarm_name"),
                "namespace": values.get("namespace"),
                "metric": values.get("metric_name"),
                "targets": sorted(_tf_refs(exprs.get("dimensions"), prefix) | _tf_refs(exprs.get("metric_query"), prefix)),
                "stat": values.get("statistic") or values.get("extended_statistic"),
                "threshold": _num_or_none(values.get("threshold")),
                "comparison": values.get("comparison_operator"),
                "has_actions": not silent,
                "silent_because": silent,
            }
        )


def _tf_block(values: dict, attr: str) -> dict:
    v = values.get(attr)
    if isinstance(v, list):
        v = v[0] if v else {}
    return v if isinstance(v, dict) else {}


def _tf_observability(addr: str, rtype: str, values: dict, inv: dict) -> None:
    """Record observability the plan already defines (see observability.py)."""
    o = inv["observability"]
    if rtype in obs.TF_NATIVE:
        sig, label = obs.TF_NATIVE[rtype]
        if sig == "dashboard":
            o["dashboards"].append(
                {"id": addr, "name": values.get("dashboard_name"), "widgets": obs.dashboard_widgets(values.get("dashboard_body"))}
            )
        obs.signal(inv, sig, label, "", rtype)
    for prefix, tool in obs.TF_TOOL_PREFIXES.items():
        if rtype.startswith(prefix):
            obs.signal(inv, "tool", tool, "", rtype, tool=tool)
    if rtype == "aws_cloudwatch_log_group":
        o["log_groups"].append(
            {"id": addr, "name": values.get("name"), "retention_days": _num_or_none(values.get("retention_in_days")) or None}
        )
    elif rtype == "aws_ecs_task_definition":
        obs.container_tools(inv, "", obs.tf_containers(values.get("container_definitions")))
    elif rtype == "aws_lambda_function":
        env = _tf_block(values, "environment").get("variables")
        obs.lambda_tools(inv, addr, values.get("function_name"), values.get("layers"), env)
        if _tf_block(values, "tracing_config").get("mode") == "Active":
            obs.signal(inv, "tracing", "X-Ray tracing", addr, "Lambda tracing Active")
    elif rtype == "aws_api_gateway_stage" and values.get("xray_tracing_enabled"):
        obs.signal(inv, "tracing", "X-Ray tracing", "", "API Gateway stage tracing")
    elif rtype == "aws_ecs_cluster":
        for x in values.get("setting") or []:
            if isinstance(x, dict) and x.get("name") == "containerInsights" and x.get("value") in ("enabled", "enhanced"):
                obs.signal(inv, "container_insights", "ECS Container Insights", addr, "cluster setting containerInsights")


def _tf_props(kind: str, val, values: dict) -> dict:
    if kind == "lambda_function":
        rc = val("reserved_concurrent_executions")
        return {
            "runtime": val("runtime"),
            "timeout_s": val("timeout", 3),
            "memory_mb": val("memory_size", 128),
            "reserved_concurrency": None if rc in (None, -1) else rc,
            "has_dlq": bool(values.get("dead_letter_config")),
            "tracing": _tf_block(values, "tracing_config").get("mode") == "Active",
        }
    if kind == "sqs_queue":
        return {
            "fifo": bool(val("fifo_queue", False)),
            "visibility_timeout_s": val("visibility_timeout_seconds", 30),
            "retention_s": val("message_retention_seconds", 345600),
        }
    if kind == "dynamodb_table":
        return {"billing_mode": val("billing_mode", "PROVISIONED"), "stream": bool(val("stream_enabled", False))}
    if kind == "rds_instance":
        return {
            "engine": val("engine"),
            "multi_az": bool(val("multi_az", False)),
            "instance_class": val("instance_class"),
            "allocated_storage_gb": _num(val("allocated_storage")),
            "cluster_member": bool(values.get("cluster_identifier")),
            "replica": bool(values.get("replicate_source_db")),
        }
    if kind == "rds_cluster":
        return {"engine": val("engine"), "multi_az": True, "global_member": bool(values.get("global_cluster_identifier"))}
    if kind == "rds_global_cluster":
        return {"engine": val("engine")}
    if kind == "nat_gateway":
        # The ID exists only after apply: a plan leaves it out (the dimension becomes a parameter), a state has it.
        return {**_known({"nat_id": val("id")}), "connectivity": val("connectivity_type", "public")}
    if kind == "waf_web_acl":
        return {"scope": val("scope", "REGIONAL"), "metric_name": _tf_block(values, "visibility_config").get("metric_name")}
    if kind == "acm_certificate":
        return _known({"arn": val("arn")})
    if kind == "eks_cluster":
        return {"container_insights": False}  # set in _finish from the add-ons
    if kind == "eks_node_group":
        sc = _tf_block(values, "scaling_config")
        return {"min": _num(sc.get("min_size")), "max": _num(sc.get("max_size"))}
    if kind == "route53_health_check":
        return {"check_type": val("type"), "fqdn": val("fqdn")}
    if kind == "load_balancer":
        return {"lb_type": val("load_balancer_type", "application"), "scheme": "internal" if val("internal", False) else "internet-facing"}
    if kind == "target_group":
        return {"protocol": val("protocol"), "target_type": val("target_type", "instance")}
    if kind == "ecs_service":
        return {"launch_type": val("launch_type"), "desired_count": val("desired_count", 1)}
    if kind == "autoscaling_group":
        return {"min": _num(val("min_size")), "max": _num(val("max_size"))}
    if kind == "apigw_v2_api":
        return {"protocol": val("protocol_type", "HTTP")}
    if kind == "schedule":
        return {"schedule": val("schedule_expression"), "group": val("group_name", "default")}
    if kind == "event_rule":
        return {"schedule": val("schedule_expression")}
    if kind == "sns_topic":
        return {"fifo": bool(val("fifo_topic", False))}
    if kind == "apigw_stage":
        return {"access_logs": bool(values.get("access_log_settings")), "tracing": bool(values.get("xray_tracing_enabled"))}
    if kind == "ecs_cluster":
        on = any(
            isinstance(x, dict) and x.get("name") == "containerInsights" and x.get("value") in ("enabled", "enhanced")
            for x in values.get("setting") or []
        )
        return {"container_insights": on}
    return {}


# ---------------------------------------------------------------------------
# Shared finishing: resolve ids, routes, derived props
# ---------------------------------------------------------------------------


def _known(d: dict) -> dict:
    """Only the entries whose value is known now (not None, not unresolved)."""
    return {k: v for k, v in d.items() if v is not None and not is_unresolved(v)}


def _first(items) -> str | None:
    items = sorted(items)
    return items[0] if items else None


def _num(v: Any) -> Any:
    try:
        return int(v)
    except (TypeError, ValueError):
        return v


def _rel(inv: dict, frm: str, rel: str, to: str, **extra) -> None:
    inv["relations"].append({"from": frm, "rel": rel, "to": to, **extra})


def _route(inv: dict, api: str, method: str, path: str, target: str | None, **extra) -> None:
    inv["routes"].append({"api": api, "method": method.upper(), "path": path, "target": target, **extra})


_ALARM_STATE = re.compile(r"""ALARM\(\s*(?:"([^"]*)"|'([^']*)'|([^)"']+?))\s*\)""")


def _rule_alarms(rule: str) -> set[str]:
    """The alarms that can set a composite alarm off: those it waits for in ALARM, not the ones that only mute it."""
    text = re.sub(r"\bNOT\s+\w+\([^)]*\)", "", rule)
    while m := re.search(r"\bNOT\s*\(", text):
        depth, end = 1, m.end()
        while depth and end < len(text):
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            end += 1
        text = text[: m.start()] + text[end:]
    names = {next(g for g in found if g) for found in _ALARM_STATE.findall(text) if any(found)}
    return {re.sub(r"^\$\{([^}.]+)[^}]*\}$", r"\1", n).split(":alarm:")[-1] for n in names}


def _notify_through_composites(inv: dict) -> None:
    """An alarm with no action of its own still notifies when a composite alarm that waits for it does."""
    composites = inv.pop("_composites", [])

    def waits_for(parent: dict, alarm: dict) -> bool:
        if parent["rule"]:
            return bool(_rule_alarms(parent["rule"]) & {alarm["id"], alarm["name"]})
        return _strip_index(alarm["id"]) in parent.get("refs", ())

    for c in composites:
        if not c["rule"]:
            inv["warnings"].append(
                f"{c['id']}: its rule is not known before apply, so every alarm it refers to is counted as able to set it off; check it"
            )
    notifying = [c for c in composites if c["notifies"]]
    for parent in notifying:  # grows while it runs: a composite can wait for another composite
        for c in composites:
            if not c["notifies"] and waits_for(parent, c):
                c["notifies"] = True
                notifying.append(c)
    for a in inv["existing_alarms"]:
        if not a["has_actions"] and any(waits_for(p, a) for p in notifying):
            a["has_actions"], a["silent_because"] = True, []


def _finish(inv: dict) -> dict:
    ids = {r["id"]: r for r in inv["resources"]}
    _notify_through_composites(inv)

    # A target group's metrics carry its load balancer as a second dimension. Such an alarm watches the target group only.
    kinds = {_strip_index(r["id"]): r["kind"] for r in inv["resources"]}
    for a in inv["existing_alarms"]:
        found = {t: kinds.get(_strip_index(t)) for t in a["targets"]}
        if "target_group" in found.values():
            a["targets"] = [t for t, kind in found.items() if kind not in ("load_balancer", "network_load_balancer")]

    # Terraform REST API paths and v2 integrations.
    rest_paths = inv.pop("_tf_rest_paths", {})
    integrations = {r["from"]: r["to"] for r in inv["relations"] if r["rel"] == "integrates"}
    listeners = inv.pop("_tf_listeners", {})
    for listener, tgs in inv.pop("_tf_listener_rules", []):
        lb = listeners.get(listener) if listener else None
        for tg in tgs:
            if lb and "target_group" in tg:
                _rel(inv, lb, "routes_to", tg)
    rest_integrations = inv.pop("_tf_rest_integrations", {})
    for route in inv["routes"]:
        ref0 = route.pop("resource_ref", None)
        if ref0 is not None and not route.get("target"):
            route["target"] = rest_integrations.get((ref0, route["method"]))
        if route.pop("rest_resource", False):
            parts, ref, guard = [], route["path"], 0
            while ref in rest_paths and guard < 20:
                part, parent = rest_paths[ref]
                parts.append(str(part))
                ref, guard = parent, guard + 1
            route["path"] = "/" + "/".join(reversed(parts))
        if route.pop("via_integration", False) and route.get("target"):
            route["target"] = integrations.get(route["target"], route["target"])
    inv["relations"] = [r for r in inv["relations"] if r["rel"] != "integrates"]
    unique_routes: dict[tuple, dict] = {}
    for route in inv["routes"]:  # count/for_each and several methods on one path give the same route twice
        unique_routes.setdefault((route["api"], route["method"], route["path"], route.get("target")), route)
    inv["routes"] = list(unique_routes.values())

    # Drop relations whose ends are not known resources (except async triggers from
    # implicit SAM sources, which still prove a Lambda is invoked asynchronously).
    kept, seen = [], set()
    for rel in inv["relations"]:
        if rel["to"] not in ids:
            continue
        if rel["from"] not in ids and not (rel["rel"] == "triggers" and rel.get("mode") == "async"):
            continue
        key = (rel["from"], rel["rel"], rel["to"])
        if key not in seen:
            seen.add(key)
            kept.append(rel)
    inv["relations"] = [r for r in kept if r["rel"] != "scales" or ids[r["to"]]["kind"] in ("ecs_service", "dynamodb_table", "rds_cluster")]

    # Nameless helper kinds take a label from what they act on, so labels match across formats.
    for rel in inv["relations"]:
        if rel["rel"] == "scales" and rel["from"] in ids:
            st = ids[rel["from"]]
            st["label"] = f"{ids[rel['to']]['label']}-scaling"
            st["flags"] = [f for f in st["flags"] if f != "name_unresolved"]

    # EKS: Container Insights comes from the amazon-cloudwatch-observability add-on.
    addons = inv.pop("_eks_addons", [])
    for item in inv["resources"]:
        if item["kind"] != "eks_cluster":
            continue
        on = any(
            a.get("addon") == "amazon-cloudwatch-observability"
            and (
                (a.get("cluster") and _strip_index(a["cluster"]) == _strip_index(item["id"]))
                or (a.get("cluster_name") and a["cluster_name"] == item["name"])
            )
            for a in addons
        )
        item["props"]["container_insights"] = on
        if on:
            obs.signal(inv, "container_insights", "EKS Container Insights", item["id"], "EKS add-on amazon-cloudwatch-observability")

    # Stages: attach stage names to their APIs.
    for rel in inv["relations"]:
        if rel["rel"] == "stage_of" and rel["from"] in ids:
            api = ids[rel["to"]]
            api["props"].setdefault("stages", []).append(ids[rel["from"]]["name"] or ids[rel["from"]]["id"])
    for item in inv["resources"]:
        if item["kind"] in ("apigw_rest_api", "apigw_v2_api"):
            item["props"]["stages"] = sorted(set(item["props"].get("stages", []))) or [
                "$default" if item["kind"] == "apigw_v2_api" else "prod"
            ]
            if not any(r["rel"] == "stage_of" and r["to"] == item["id"] for r in inv["relations"]):
                item["flags"].append("stage_assumed")

    # Lambda derived props.
    for item in inv["resources"]:
        if item["kind"] == "lambda_function":
            triggers = [r for r in inv["relations"] if r["rel"] == "triggers" and r["to"] == item["id"]]
            item["props"]["invoked_async"] = any(r.get("mode") == "async" for r in triggers) or any(
                r["rel"] == "async_config" and r["to"] == item["id"] for r in inv["relations"]
            )
            item["props"]["polls"] = sorted(r["from"] for r in triggers if r.get("mode") == "poll")
            item["props"]["polls_stream"] = any(
                r.get("mode") == "poll" and r["from"] in ids and ids[r["from"]]["kind"] == "dynamodb_table" for r in triggers
            )
            item["props"]["scheduled"] = any(
                r["from"] in ids and ids[r["from"]]["kind"] in ("event_rule", "schedule") and ids[r["from"]]["props"].get("schedule")
                for r in triggers
            )
            item["props"]["behind_api"] = any(rt.get("target") == item["id"] for rt in inv["routes"])
        if item["kind"] == "sqs_queue":
            item["props"]["is_dlq"] = any(r["rel"] == "dead_letter_queue" and r["to"] == item["id"] for r in inv["relations"])
            item["props"]["has_dlq"] = any(r["rel"] == "dead_letter_queue" and r["from"] == item["id"] for r in inv["relations"])
        if item["kind"] == "load_balancer":
            item["props"]["target_groups"] = sorted(
                r["to"] for r in inv["relations"] if r["rel"] == "routes_to" and r["from"] == item["id"]
            )

    # Environments from tags.
    envs = set()
    for item in inv["resources"]:
        for k, v in item["tags"].items():
            if k.lower() in ENV_TAG_KEYS and v and not is_unresolved(v):
                envs.add(v)
                item["env"] = v
    inv["environments"] = sorted(envs)

    # Drop internal-only helper relations from the public contract.
    inv["relations"] = [r for r in inv["relations"] if r["rel"] != "async_config"]
    inv["resources"].sort(key=lambda r: (r["kind"], r["label"]))
    inv["routes"].sort(key=lambda r: (r["api"], r["path"], r["method"]))
    inv["unresolved"] = sorted({f"{r['label']}: {f}" for r in inv["resources"] for f in r["flags"] if f.endswith("_unresolved")})
    return inv


# ---------------------------------------------------------------------------
# Entry point and parity view
# ---------------------------------------------------------------------------


def detect_format(path: Path) -> str:
    if path.is_dir():
        if list(path.glob("*.template.json")):
            return "cdk"
        raise ValueError(f"{path}: directory without *.template.json (run `cdk synth` first, or pass a file)")
    if path.suffix == ".json":
        head = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(head, dict) and ("planned_values" in head or _is_state(head)):
            return "terraform"  # OpenTofu writes the same plan and state format; pass --format opentofu to label it
        if isinstance(head, dict) and "Resources" in head:
            return "cdk" if "CDKMetadata" in head.get("Resources", {}) else "cloudformation"
        raise ValueError(f"{path}: JSON is neither a plan (planned_values), a state (values) nor a template (Resources)")
    if path.suffix in (".yaml", ".yml", ".template"):
        return "cloudformation"
    if path.suffix in (".tf", ".hcl"):
        raise ValueError(
            f"{path}: HCL is not read directly. Run `terraform show -json > state.json` (current state, no plan needed) "
            "or `terraform plan -out plan.out && terraform show -json plan.out > plan.json`."
        )
    raise ValueError(f"{path}: unknown IaC format")


def build_inventory(paths: list[str | Path], parameters: dict | None = None, fmt: str | None = None, layout: str | None = None) -> dict:
    ps: list[Path] = []
    units: dict[Path, str] = {}
    for raw in paths:
        text = str(raw)
        name, sep, rest = text.partition("=")
        if sep and name and "/" not in name and not Path(text).exists():  # UNIT=path names a Terragrunt unit
            ps.append(Path(rest))
            units[Path(rest)] = name
        else:
            ps.append(Path(raw))
    fmts = {detect_format(p) for p in ps}
    if len(fmts) > 1:
        raise ValueError(f"mixed formats in one run: {sorted(fmts)}; run once per stack")
    detected = fmts.pop()
    if fmt == "opentofu" and detected == "terraform":
        detected = "opentofu"
    fmt = detected
    if fmt in ("terraform", "opentofu"):
        return read_terraform_plan(ps, fmt, units, layout)
    files: list[Path] = []
    for p in ps:
        files.extend(sorted(p.glob("*.template.json")) if p.is_dir() else [p])
    return read_cloudformation(files, fmt, parameters)


def empty() -> dict:
    """An inventory with nothing in it, for asking the core questions before the IaC is read."""
    return _finish(_empty_inventory("none", []))


def comparable(inv: dict) -> dict:
    """The format-independent view used by the parity test."""
    ids = {r["id"]: r["label"] for r in inv["resources"]}

    def norm(v: Any) -> Any:
        if isinstance(v, list):
            return [ids.get(x, x) if isinstance(x, str) else x for x in v]
        return v

    return {
        "resources": sorted(
            (r["kind"], r["label"], json.dumps({k: norm(v) for k, v in r["props"].items()}, sort_keys=True, default=str))
            for r in inv["resources"]
            if r["kind"] != "apigw_stage"
        ),
        "relations": sorted(
            (ids.get(r["from"], r["from"]), r["rel"], ids.get(r["to"], r["to"]))
            for r in inv["relations"]
            if r["from"] in ids and r["rel"] != "stage_of"
        ),
        "routes": sorted((ids.get(r["api"], r["api"]), r["method"], r["path"], ids.get(r["target"], r["target"])) for r in inv["routes"]),
        "environments": inv["environments"],
        "observability": obs.comparable(inv),
    }
