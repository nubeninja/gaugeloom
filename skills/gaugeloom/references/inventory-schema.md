# Inventory schema (v1)

The inventory is the contract between the readers and everything else. Every input format
gives the same `comparable()` view: resources (kind, label, props), relations, routes and
environments. `tests/test_gaugeloom.py::test_inventory_parity_across_formats` enforces this.

## Top level

| Field | Meaning |
|---|---|
| `source` | `{format, paths}`, plus `layout` (`terragrunt` or `terraform-units`) and `units` (names) when several plan or state JSONs were read as separate root modules. The format is cloudformation, cdk, terraform or opentofu |
| `conventions_raw` | Samples of how the user names and tags resources: name strings with the `var.`/`local.` references or `${Param}` chain that built them, tags references, literal common tags, provider `default_tags`. `conventions.naming()` turns them into the prefix, separator and tag style the generators use |
| `regions` | From the Terraform AWS provider config; when the provider takes it from a local or module, from the `region` value (AWS provider v6) or ARN of the planned resources, most frequent first. Empty for CloudFormation and CDK |
| `resources` | Normalized resources (below) |
| `relations` | `{from, rel, to, mode?}`. Rels: `dead_letter_queue`, `triggers` (mode poll or async), `routes_to`, `runs_on`, `scales`, `member_of`, `stage_of`, `protects` |
| `routes` | `{api, method, path, target}` from API Gateway methods and routes |
| `existing_alarms` | Alarms already in the IaC: `{id, name, namespace, metric, targets, stat, threshold, comparison, has_actions, silent_because}`. `has_actions` is false when the alarm notifies nobody; `silent_because` then says why: `no_actions` (none listed, or the list or variable is empty), `actions_disabled` (switched off), or both. An alarm that sets off a composite alarm that notifies has `has_actions` true. A target group alarm targets only the target group, not the load balancer in its dimensions |
| `observability` | What the IaC already has: `dashboards` `{id, name, widgets}` (each metric widget lists its series `{namespace, metric, dims, stat, region}`, with `.` and `...` shorthand expanded and `SEARCH()` expressions kept as `search_text`, so the design can skip graphs that already exist), `log_groups` `{id, name, retention_days}`, and `signals` `{type, label, where, evidence, tool?}`. Signal types: `tool` (Datadog, New Relic, Dynatrace, OpenTelemetry, Lambda Insights, Grafana Agent, Sentry and others, from layers, environment variable names, container images and Terraform provider resources), `tracing`, `container_insights`, `dashboard`, `composite_alarm`, `anomaly_detector`, `metric_stream`, `metric_filter`, `log_subscription`, `canary`, `xray`, `application_insights`, `rum`, `internet_monitor`, `cross_account`, `prometheus`, `grafana`. Environment variable values are never read |
| `environments` | Distinct values of the `Environment`, `Env` or `Stage` tags |
| `unresolved` | Values that could not be known offline |
| `unsupported` | Resource types gaugeloom does not know. They are listed, not monitored |
| `read` | Counts of everything read: `total`, `wiring` (helper types such as routes, subscriptions, add-ons), `no_metrics` (IAM, networking, DNS records, ECR) and `observability`. With `resources` and `unsupported` they account for every resource in the input; the preview's "What gaugeloom read" panel shows them |
| `warnings` | Reader notes, for example a SAM transform or a resource planned for deletion |

## Resource

Each resource has these fields:

- `kind`
- `id`: the logical ID or plan address (`unit:address` when read as Terragrunt units)
- `unit`: the Terragrunt unit name, only when units were read
- `name`: the physical name, or null if unresolved
- `label`: the name, or the ID when there is no name
- `source_type`
- `props`
- `tags`
- `flags`
- `env`

Derived props:

- Lambda: `invoked_async`, `scheduled`, `polls`, `behind_api`
- SQS: `is_dlq`, `has_dlq`
- load balancer: `target_groups`
- API Gateway: `stages`

## Kinds

| Kind | CloudFormation / SAM | Terraform |
|---|---|---|
| lambda_function | AWS::Lambda::Function, AWS::Serverless::Function | aws_lambda_function |
| sqs_queue | AWS::SQS::Queue | aws_sqs_queue |
| dynamodb_table | AWS::DynamoDB::Table, GlobalTable, Serverless::SimpleTable | aws_dynamodb_table |
| rds_instance | AWS::RDS::DBInstance | aws_db_instance |
| rds_cluster | AWS::RDS::DBCluster | aws_rds_cluster |
| load_balancer | AWS::ElasticLoadBalancingV2::LoadBalancer (type application) | aws_lb, aws_alb |
| target_group | AWS::ElasticLoadBalancingV2::TargetGroup | aws_lb_target_group |
| ecs_service / ecs_cluster | AWS::ECS::Service / Cluster | aws_ecs_service / cluster |
| ec2_instance | AWS::EC2::Instance | aws_instance |
| autoscaling_group / scalable_target | AWS::AutoScaling::AutoScalingGroup / ApplicationAutoScaling::ScalableTarget | aws_autoscaling_group / aws_appautoscaling_target |
| apigw_rest_api / apigw_v2_api / apigw_stage | AWS::ApiGateway::RestApi, Serverless::Api / ApiGatewayV2::Api, Serverless::HttpApi / stages | aws_api_gateway_rest_api / aws_apigatewayv2_api / stages |
| event_rule / schedule | AWS::Events::Rule / AWS::Scheduler::Schedule | aws_cloudwatch_event_rule / aws_scheduler_schedule |
| sns_topic | AWS::SNS::Topic | aws_sns_topic |
| state_machine | AWS::StepFunctions::StateMachine | aws_sfn_state_machine |
| eks_cluster / eks_node_group | AWS::EKS::Cluster / Nodegroup | aws_eks_cluster / aws_eks_node_group |
| rds_global_cluster | AWS::RDS::GlobalCluster | aws_rds_global_cluster (Aurora cluster instances, aws_rds_cluster_instance, are rds_instance) |
| nat_gateway | AWS::EC2::NatGateway | aws_nat_gateway |
| waf_web_acl | AWS::WAFv2::WebACL | aws_wafv2_web_acl |
| acm_certificate | AWS::CertificateManager::Certificate | aws_acm_certificate |
| route53_health_check | AWS::Route53::HealthCheck | aws_route53_health_check |
| prometheus_workspace, grafana_workspace | detected for facts only | same |

Relations and routes also come from helper types that are not listed as resources:

- event source mappings
- SNS subscriptions
- WAF web ACL associations (`protects`) and EKS add-ons (the `amazon-cloudwatch-observability` add-on sets the cluster's `container_insights`)
- EventBridge targets
- API methods, resources, integrations and routes
- listeners and listener rules

Networking, IAM, DNS records, logs, KMS and packaging types have no metrics of their own; they are counted under `read.no_metrics`, never dropped silently.

## Facts (used by questions and the designer)

- `has_db`, `has_relational_db`, `multi_az`
- `has_queue`, `queue_has_dlq`, `queue_missing_dlq`
- `has_async_lambda`, `has_scheduled_jobs`
- `has_autoscaling`, `has_public_entrypoint`, `has_compute`
- `has_eks`, `has_amp`, `has_amg`
- `regions_count`, `envs_detected`, `envs`, `entrypoints`
- `existing_alarm_count`, `existing_dashboards` (names), `unresolved_count`, `resource_count`
- `has_existing_observability` (alarms, dashboards or any signal except log groups, access
  logs and log subscriptions), `existing_tools`, `iac_format`
- app hints: `hint_routes`, `hint_services`
- `tier2_suggestion_count`, which `run.py questions` adds
- `subjects`: the resource labels each question names (`existing_obs` holds the summary of
  what was found)

## Reading rules

- **CloudFormation intrinsics** resolve offline from parameter defaults (or `--param`):
  - `Ref` to a parameter, `Fn::Sub`, `Fn::Join` and `Fn::Select` resolve.
  - Pseudo parameters (`AWS::StackName`), `Fn::GetAtt` and conditions stay unresolved.
- **Terraform** values come from `planned_values`. Unknown values come from
  `after_unknown` and are flagged. Relations come from `configuration` expression references.
  Instances created by `count` and `for_each` map back to their configuration address.
  Resources planned only for deletion are left out.
- **Terraform state** (`terraform show -json` with no plan file) has `values` instead of
  `planned_values` and no `configuration`. Relations are recovered by value: an attribute that
  holds another resource's ARN, name, identifier, URL or ID (also inside JSON strings, and path
  segments such as `service/<cluster>/<service>`) refers to it, when exactly one resource has that
  value. This also finds references across modules. Regions come from the ARNs. A warning
  records that the inventory came from a state.
