# Roadmap

What is planned after v0.1, roughly in order. Nothing here is promised by a date. Vote with a
thumbs-up on the matching issue, or [request a feature](../CONTRIBUTING.md#request-or-suggest-a-feature).

## Known gaps today

These are real limits, stated plainly so nobody finds out in production:

- **One region per run.** Multi-region stacks (an Aurora global database, a failover region,
  Route 53 health checks in us-east-1) are designed one region at a time, and the cross-region
  signals are listed as left out.
- **Thresholds come from the IaC, your answers and your docs, not your history.** An alarm whose
  number nobody gave waits for an answer; gaugeloom cannot yet tune values from real metric data.
- **No drift check.** Nothing stops a new resource from landing without an alarm after the
  design is applied.
- **Generated test fixtures.** The Terraform plan and CDK fixtures are generated, not real tool
  output; real-world runs (two stacks so far) work, but the fixtures should be replaced.
- **YACE metric names** follow YACE's naming code; only one is confirmed from its README.
- **Kubernetes is read from rendered manifests only.** Helm charts must be rendered first, CronJobs
  and Jobs have no Container Insights metrics, and there is no kube-state-metrics output yet.
- **Not covered yet:** ElastiCache, Kinesis Data Streams, API Gateway WebSocket, DynamoDB global
  table replication, CloudFront, Pulumi, Bicep, Azure and GCP.

## Next (v0.1.x to v0.2)

- Real `terraform show -json` and `cdk synth` fixtures; `promtool` and `cfn-lint` in CI.
- Baseline eval: the same stacks designed with and without gaugeloom, scored blind, results in
  the README.
- Threshold calibration offline: feed a CloudWatch metric CSV export, get thresholds from your
  own percentiles instead of defaults (still no AWS access from gaugeloom).
- `AWS::ApplicationSignals::ServiceLevelObjective` as an output for journey SLOs.
- Resource types: ElastiCache, Kinesis Data Streams, CloudFront, API Gateway WebSocket.
- Kubernetes: kube-state-metrics Prometheus rules and job metrics.

## Later (v0.3+)

- **CI drift check**: a GitHub Action that reads the plan on each pull request and fails when a
  new resource has no alarm and no recorded "considered, not alerted" reason.
- **Multi-region view**: one design across regions, with cross-region signals.
- Output in the input's own IaC language for CDK (constructs).
- Datadog monitors and dashboards as an output.
- Global preferences learned across projects (today `--generalize` learns per project).
- Pulumi and Bicep inputs; Azure and GCP after that.

## Not planned

- Live account access, or running `apply` / `deploy` for you.
- Dollar cost estimates beyond the cost flag per custom metric.
