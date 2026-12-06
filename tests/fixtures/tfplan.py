"""Build Terraform/OpenTofu plan JSON fixtures in the `terraform show -json` format.

The sandbox that produced v0.1 could not download providers, so the plan fixtures are
built here from a compact spec that mirrors each fixture's `main.tf`. The shape follows the
documented JSON output format (format_version 1.2): planned_values, resource_changes with
after_unknown, and configuration with expression references.

To replace a fixture with a real plan:

    cd tests/fixtures/<arch>
    terraform init && terraform plan -out plan.out && terraform show -json plan.out > terraform.plan.json
    tofu init && tofu plan -out plan.out && tofu show -json plan.out > opentofu.plan.json

Run `python tests/fixtures/tfplan.py` to rebuild the generated fixtures.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent


def R(address: str, values: dict, unknown: list[str] | None = None, refs: dict | None = None) -> dict:  # noqa: N802
    return {"address": address, "values": values, "unknown": unknown or [], "refs": refs or {}}


def build(resources: list[dict], region: str, tool_version: str) -> dict:
    planned, changes, config = [], [], []
    for r in resources:
        rtype, name = r["address"].split(".", 1)
        values = dict(r["values"])
        for u in r["unknown"]:
            values.pop(u, None)
        planned.append(
            {
                "address": r["address"],
                "mode": "managed",
                "type": rtype,
                "name": name,
                "provider_name": "registry.terraform.io/hashicorp/aws",
                "schema_version": 0,
                "values": values,
                "sensitive_values": {},
            }
        )
        changes.append(
            {
                "address": r["address"],
                "mode": "managed",
                "type": rtype,
                "name": name,
                "provider_name": "registry.terraform.io/hashicorp/aws",
                "change": {
                    "actions": ["create"],
                    "before": None,
                    "after": values,
                    "after_unknown": {u: True for u in r["unknown"] + ["arn", "id"]},
                    "before_sensitive": False,
                    "after_sensitive": {},
                },
            }
        )
        exprs = {}
        for k, v in r["values"].items():
            if k in r["refs"]:
                continue
            if isinstance(v, (str, int, float, bool)):
                exprs[k] = {"constant_value": v}
        for k, targets in r["refs"].items():
            refs = []
            for t in targets:
                refs.append(t)
                refs.append(".".join(t.split(".")[:2]))
            exprs[k] = {"references": refs}
        config.append(
            {
                "address": r["address"],
                "mode": "managed",
                "type": rtype,
                "name": name,
                "provider_config_key": "aws",
                "expressions": exprs,
                "schema_version": 0,
            }
        )
    return {
        "format_version": "1.2",
        "terraform_version": tool_version,
        "planned_values": {"root_module": {"resources": planned}},
        "resource_changes": changes,
        "configuration": {
            "provider_config": {
                "aws": {
                    "name": "aws",
                    "full_name": "registry.terraform.io/hashicorp/aws",
                    "expressions": {"region": {"constant_value": region}},
                }
            },
            "root_module": {"resources": config},
        },
        "timestamp": "2026-12-06T00:00:00Z",
        "applyable": True,
        "complete": True,
        "errored": False,
    }


TAGS = {"Environment": "prod"}


def lam(name: str, fn: str, timeout: int, memory: int, reserved: int = -1) -> dict:
    return R(
        f"aws_lambda_function.{name}",
        {
            "function_name": fn,
            "runtime": "python3.12",
            "handler": "app.handler",
            "timeout": timeout,
            "memory_size": memory,
            "reserved_concurrent_executions": reserved,
            "dead_letter_config": [],
            "tags": TAGS,
            "tags_all": TAGS,
        },
        unknown=["role"],
        refs={"role": ["aws_iam_role.lambda.arn"]},
    )


SERVERLESS_API = [
    R("aws_iam_role.lambda", {"name": "prod-orders-lambda"}),
    R(
        "aws_dynamodb_table.orders",
        {
            "name": "prod-orders",
            "billing_mode": "PAY_PER_REQUEST",
            "hash_key": "pk",
            "stream_enabled": False,
            "tags": TAGS,
            "tags_all": TAGS,
        },
    ),
    R(
        "aws_sqs_queue.orders_dlq",
        {
            "name": "prod-orders-dlq",
            "fifo_queue": False,
            "visibility_timeout_seconds": 30,
            "message_retention_seconds": 1209600,
            "tags": TAGS,
            "tags_all": TAGS,
        },
    ),
    R(
        "aws_sqs_queue.orders",
        {
            "name": "prod-orders-queue",
            "fifo_queue": False,
            "visibility_timeout_seconds": 180,
            "message_retention_seconds": 345600,
            "redrive_policy": None,
            "tags": TAGS,
            "tags_all": TAGS,
        },
        unknown=["redrive_policy"],
        refs={"redrive_policy": ["aws_sqs_queue.orders_dlq.arn"]},
    ),
    lam("create_order", "prod-create-order", 10, 256),
    lam("get_order", "prod-get-order", 5, 128),
    lam("fulfil_order", "prod-fulfil-order", 30, 512, reserved=20),
    lam("nightly_report", "prod-nightly-report", 300, 1024),
    R(
        "aws_lambda_event_source_mapping.fulfil",
        {"batch_size": 10, "event_source_arn": None, "function_name": None},
        unknown=["event_source_arn", "function_name"],
        refs={"event_source_arn": ["aws_sqs_queue.orders.arn"], "function_name": ["aws_lambda_function.fulfil_order.arn"]},
    ),
    R(
        "aws_cloudwatch_event_rule.nightly",
        {"name": "prod-nightly-report", "schedule_expression": "cron(0 2 * * ? *)", "tags": TAGS, "tags_all": TAGS},
    ),
    R(
        "aws_cloudwatch_event_target.nightly",
        {"target_id": "report", "rule": "prod-nightly-report"},
        unknown=["arn"],
        refs={"rule": ["aws_cloudwatch_event_rule.nightly.name"], "arn": ["aws_lambda_function.nightly_report.arn"]},
    ),
    R("aws_api_gateway_rest_api.orders", {"name": "prod-orders-api", "tags": TAGS, "tags_all": TAGS}, unknown=["root_resource_id"]),
    R(
        "aws_api_gateway_resource.orders",
        {"path_part": "orders"},
        unknown=["rest_api_id", "parent_id"],
        refs={"rest_api_id": ["aws_api_gateway_rest_api.orders.id"], "parent_id": ["aws_api_gateway_rest_api.orders.root_resource_id"]},
    ),
    R(
        "aws_api_gateway_resource.order_id",
        {"path_part": "{id}"},
        unknown=["rest_api_id", "parent_id"],
        refs={"rest_api_id": ["aws_api_gateway_rest_api.orders.id"], "parent_id": ["aws_api_gateway_resource.orders.id"]},
    ),
    R(
        "aws_api_gateway_method.post_orders",
        {"http_method": "POST", "authorization": "NONE"},
        unknown=["rest_api_id", "resource_id"],
        refs={"rest_api_id": ["aws_api_gateway_rest_api.orders.id"], "resource_id": ["aws_api_gateway_resource.orders.id"]},
    ),
    R(
        "aws_api_gateway_method.get_order",
        {"http_method": "GET", "authorization": "NONE"},
        unknown=["rest_api_id", "resource_id"],
        refs={"rest_api_id": ["aws_api_gateway_rest_api.orders.id"], "resource_id": ["aws_api_gateway_resource.order_id.id"]},
    ),
    R(
        "aws_api_gateway_integration.post_orders",
        {"http_method": "POST", "type": "AWS_PROXY", "integration_http_method": "POST"},
        unknown=["rest_api_id", "resource_id", "uri"],
        refs={
            "rest_api_id": ["aws_api_gateway_rest_api.orders.id"],
            "resource_id": ["aws_api_gateway_resource.orders.id"],
            "uri": ["aws_lambda_function.create_order.invoke_arn"],
        },
    ),
    R(
        "aws_api_gateway_integration.get_order",
        {"http_method": "GET", "type": "AWS_PROXY", "integration_http_method": "POST"},
        unknown=["rest_api_id", "resource_id", "uri"],
        refs={
            "rest_api_id": ["aws_api_gateway_rest_api.orders.id"],
            "resource_id": ["aws_api_gateway_resource.order_id.id"],
            "uri": ["aws_lambda_function.get_order.invoke_arn"],
        },
    ),
    R("aws_api_gateway_deployment.orders", {}, unknown=["rest_api_id"], refs={"rest_api_id": ["aws_api_gateway_rest_api.orders.id"]}),
    R(
        "aws_api_gateway_stage.v1",
        {"stage_name": "v1"},
        unknown=["rest_api_id", "deployment_id"],
        refs={"rest_api_id": ["aws_api_gateway_rest_api.orders.id"], "deployment_id": ["aws_api_gateway_deployment.orders.id"]},
    ),
    R("aws_sns_topic.alerts", {"name": "prod-alerts", "fifo_topic": False, "tags": TAGS, "tags_all": TAGS}),
]


def main() -> None:
    from three_tier_spec import THREE_TIER  # noqa: PLC0415

    specs = {"serverless-api": SERVERLESS_API, "three-tier": THREE_TIER}
    for arch, spec in specs.items():
        d = HERE / arch
        d.mkdir(exist_ok=True)
        (d / "terraform.plan.json").write_text(json.dumps(build(spec, "eu-west-1", "1.14.0"), indent=1) + "\n")
        (d / "opentofu.plan.json").write_text(json.dumps(build(spec, "eu-west-1", "1.10.0"), indent=1) + "\n")


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(HERE))
    main()
