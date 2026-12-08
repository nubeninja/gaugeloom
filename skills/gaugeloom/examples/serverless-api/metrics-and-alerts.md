# Metrics and alerts: prod

Every metric the dashboards show and every alert the design creates, in plain language. `observability-design.md` explains the reasoning; `preview/dashboard.html` shows the layout.

## Metrics on the dashboard

### prod-orders-api (apigw rest api, `AWS/ApiGateway`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `Count` | SampleCount | traffic | API requests received. Traffic. | no (dashboard only) |
| `5XXError` | Average | errors | Server-side errors (HTTP 5xx) on a REST API; the Average is the error ratio. | no (dashboard only) |
| `4XXError` | Average | errors | Client-side errors (HTTP 4xx) on a REST API; the Average is the ratio. A spike often means a broken client or auth. | no (dashboard only) |
| `Latency` | p99 | latency | Time from API Gateway receiving a request to returning the response, in milliseconds. What users feel. | page: 800 |
| `IntegrationLatency` | p99 | latency | Time the backend (integration) took to respond, in milliseconds. Latency minus this is API Gateway overhead. | no (dashboard only) |

Source: https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-metrics-and-dimensions.html

### prod-create-order (lambda function, `AWS/Lambda`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `Invocations` | Sum | traffic | Times the function code ran, successful or not. Traffic into the function. | no (dashboard only) |
| `Errors` | Sum | errors | Invocations that ended in a function error (unhandled exception, timeout, out of memory). | no (dashboard only) |
| `Throttles` | Sum | saturation | Invocation requests rejected because the function hit its concurrency limit. | no (dashboard only) |
| `Duration` | p99 | latency | Time the function code ran per invocation, in milliseconds; compare with the configured timeout. | no (dashboard only) |
| `ConcurrentExecutions` | Maximum | saturation | Function instances running at the same moment; saturation against the account or reserved limit. | no (dashboard only) |

Source: https://docs.aws.amazon.com/lambda/latest/dg/monitoring-metrics-types.html

### prod-fulfil-order (lambda function, `AWS/Lambda`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `Invocations` | Sum | traffic | Times the function code ran, successful or not. Traffic into the function. | no (dashboard only) |
| `Errors` | Sum | errors | Invocations that ended in a function error (unhandled exception, timeout, out of memory). | ticket: 1.5 |
| `Throttles` | Sum | saturation | Invocation requests rejected because the function hit its concurrency limit. | ticket: 1 |
| `Duration` | p99 | latency | Time the function code ran per invocation, in milliseconds; compare with the configured timeout. | ticket: 24000 |
| `ConcurrentExecutions` | Maximum | saturation | Function instances running at the same moment; saturation against the account or reserved limit. | no (dashboard only) |

Source: https://docs.aws.amazon.com/lambda/latest/dg/monitoring-metrics-types.html

### prod-get-order (lambda function, `AWS/Lambda`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `Invocations` | Sum | traffic | Times the function code ran, successful or not. Traffic into the function. | no (dashboard only) |
| `Errors` | Sum | errors | Invocations that ended in a function error (unhandled exception, timeout, out of memory). | no (dashboard only) |
| `Throttles` | Sum | saturation | Invocation requests rejected because the function hit its concurrency limit. | no (dashboard only) |
| `Duration` | p99 | latency | Time the function code ran per invocation, in milliseconds; compare with the configured timeout. | no (dashboard only) |
| `ConcurrentExecutions` | Maximum | saturation | Function instances running at the same moment; saturation against the account or reserved limit. | no (dashboard only) |

Source: https://docs.aws.amazon.com/lambda/latest/dg/monitoring-metrics-types.html

### prod-nightly-report (lambda function, `AWS/Lambda`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `Invocations` | Sum | traffic | Times the function code ran, successful or not. Traffic into the function. | no (dashboard only) |
| `Errors` | Sum | errors | Invocations that ended in a function error (unhandled exception, timeout, out of memory). | ticket: 1.5 |
| `Throttles` | Sum | saturation | Invocation requests rejected because the function hit its concurrency limit. | ticket: 1 |
| `Duration` | p99 | latency | Time the function code ran per invocation, in milliseconds; compare with the configured timeout. | ticket: 240000 |
| `ConcurrentExecutions` | Maximum | saturation | Function instances running at the same moment; saturation against the account or reserved limit. | no (dashboard only) |
| `AsyncEventsDropped` | Sum | errors | Asynchronous events dropped without running (expired, out of retries, no destination). | ticket: 0 |
| `AsyncEventAge` | Maximum | latency | Time an asynchronous event waited in Lambda's internal queue before running, in milliseconds. Grows with retries and throttling. | no (dashboard only) |

Source: https://docs.aws.amazon.com/lambda/latest/dg/monitoring-metrics-types.html

### prod-orders (dynamodb table, `AWS/DynamoDB`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `ConsumedReadCapacityUnits` | Sum | traffic | Read capacity used. Read traffic, and cost on on-demand tables. | no (dashboard only) |
| `ConsumedWriteCapacityUnits` | Sum | traffic | Write capacity used. Write traffic, and cost on on-demand tables. | no (dashboard only) |
| `ReadThrottleEvents` | Sum | saturation | Read requests throttled because they exceeded capacity. | no (dashboard only) |
| `WriteThrottleEvents` | Sum | saturation | Write requests throttled because they exceeded capacity. | no (dashboard only) |
| `SystemErrors` | Sum | errors | Requests that failed with an HTTP 500 from DynamoDB itself, per operation. | no (dashboard only) |
| `SuccessfulRequestLatency` | Average | latency | Service-side latency of successful requests, in milliseconds, per operation. | no (dashboard only) |

Source: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/metrics-dimensions.html

### prod-nightly-report (event rule, `AWS/Events`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `Invocations` | Sum | traffic | Times the rule invoked its targets. For a schedule, missing data means a missed run. | ticket: 1 |
| `FailedInvocations` | Sum | errors | Invocations that failed permanently (after retries) to reach a target. | no (dashboard only) |
| `ThrottledRules` | Sum | saturation | Times the rule's invocations were throttled by the account quota, delaying delivery. | no (dashboard only) |
| `InvocationsSentToDlq` | Sum | errors | Events moved to the rule target's dead-letter queue after failing. | no (dashboard only) |

Source: https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-monitoring.html

### prod-alerts (sns topic, `AWS/SNS`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `NumberOfMessagesPublished` | Sum | traffic | Messages published to the topic. Producer traffic. | no (dashboard only) |
| `NumberOfNotificationsDelivered` | Sum | traffic | Messages delivered to subscribers that accepted them. | no (dashboard only) |
| `NumberOfNotificationsFailed` | Sum | errors | Messages SNS could not deliver to a subscriber after retries. | no (dashboard only) |
| `NumberOfNotificationsFilteredOut` | Sum | traffic | Messages rejected by subscription filter policies. Not an error, but a sudden change means a producer or filter changed. | no (dashboard only) |
| `NumberOfNotificationsRedrivenToDlq` | Sum | errors | Failed deliveries moved to a subscription's dead-letter queue. | no (dashboard only) |

Source: https://docs.aws.amazon.com/sns/latest/dg/sns-monitoring-using-cloudwatch.html

### prod-orders-dlq (sqs queue, `AWS/SQS`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `ApproximateAgeOfOldestMessage` | Maximum | latency | Age of the oldest message waiting in the queue, in seconds. How stale the work is. | ticket: 967680 |
| `ApproximateNumberOfMessagesVisible` | Average | saturation | Messages waiting to be received. Backlog depth. | ticket: 0 |
| `NumberOfMessagesSent` | Sum | traffic | Messages added to the queue. Producer traffic. | no (dashboard only) |
| `NumberOfMessagesDeleted` | Sum | traffic | Messages deleted after processing. Consumer throughput. | no (dashboard only) |
| `ApproximateNumberOfMessagesNotVisible` | Maximum | saturation | Messages received by a consumer but not yet deleted (in flight). | no (dashboard only) |

Source: https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-available-cloudwatch-metrics.html

### prod-orders-queue (sqs queue, `AWS/SQS`)

| Metric | Statistic | Signal | What it tells you | Alerted |
|---|---|---|---|---|
| `ApproximateAgeOfOldestMessage` | Maximum | latency | Age of the oldest message waiting in the queue, in seconds. How stale the work is. | page: 120, ticket: 276480 |
| `ApproximateNumberOfMessagesVisible` | Average | saturation | Messages waiting to be received. Backlog depth. | no (dashboard only) |
| `NumberOfMessagesSent` | Sum | traffic | Messages added to the queue. Producer traffic. | no (dashboard only) |
| `NumberOfMessagesDeleted` | Sum | traffic | Messages deleted after processing. Consumer throughput. | no (dashboard only) |
| `ApproximateNumberOfMessagesNotVisible` | Maximum | saturation | Messages received by a consumer but not yet deleted (in flight). | no (dashboard only) |

Source: https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-available-cloudwatch-metrics.html

## Alerts

### Place and track orders: error budget burning 14.4x too fast

- **Severity:** page  
- **Signal:** SLO error-budget burn rate (composite of a long and a short window)  
- **Fires when:** 1.44 (error ratio above 1.44% in both the 1h and 5m windows spends 2% of a 30-day budget in 1 hour for a 99.9% SLO) - derived  
- **Why it exists:** Users of 'Place and track orders' are getting errors fast enough to exhaust the error budget.  
- **First action:** Check the latest deploy first and roll back if it correlates; then follow the failing dependency on the dashboard's top row.  
- **Source:** https://sre.google/workbook/alerting-on-slos/

### Place and track orders: p99 latency above 800 ms

- **Severity:** page  
- **Metric:** `AWS/ApiGateway` `Latency` (p99), Time from API Gateway receiving a request to returning the response, in milliseconds. What users feel.  
- **Fires when:** 800 (your target: 99% of requests under 800 ms, held for 15 minutes) - answer  
- **Why it exists:** Users of 'Place and track orders' wait longer than the target you set.  
- **First action:** Compare with the last deploy and the downstream latency panels (database, functions) to find the slow hop.  
- **Source:** https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-metrics-and-dimensions.html

### prod-orders-queue: oldest message too old

- **Severity:** page  
- **Metric:** `AWS/SQS` `ApproximateAgeOfOldestMessage` (Maximum), Age of the oldest message waiting in the queue, in seconds. How stale the work is.  
- **Fires when:** 120 (oldest message older than 120s (your staleness answer)) - answer  
- **Why it exists:** Messages are waiting longer than users or downstream jobs can tolerate.  
- **First action:** Check the consumer's errors and throttles; scale consumers or move a poison message to the DLQ.  
- **Source:** https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Best_Practice_Recommended_Alarms_AWS_Services.html

### prod-fulfil-order: duration close to the timeout

- **Severity:** ticket  
- **Metric:** `AWS/Lambda` `Duration` (p90), Time the function code ran per invocation, in milliseconds; compare with the configured timeout.  
- **Fires when:** 24000 (80% of the 30s timeout in the IaC (your limit answer)) - derived  
- **Why it exists:** Invocations that reach the timeout fail; this fires while they still succeed.  
- **First action:** Check downstream latency (database, HTTP calls); raise the timeout or memory only after finding the slow call.  
- **Source:** https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Best_Practice_Recommended_Alarms_AWS_Services.html

### prod-fulfil-order: error rate above threshold

- **Severity:** ticket  
- **Metric:** `AWS/Lambda` `Errors` (Sum), Invocations that ended in a function error (unhandled exception, timeout, out of memory).  
- **Fires when:** 1.5 (3x your normal error rate of 0.5%) - derived  
- **Why it exists:** Failed invocations of a worker or job are failed work; nobody else will notice.  
- **First action:** Open the function's log group for the error pattern; check the last deploy and downstream throttling.  
- **Source:** https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Best_Practice_Recommended_Alarms_AWS_Services.html

### prod-fulfil-order: invocations throttled

- **Severity:** ticket  
- **Metric:** `AWS/Lambda` `Throttles` (Sum), Invocation requests rejected because the function hit its concurrency limit.  
- **Fires when:** 1 (throttled in every minute for 5 minutes: retries are no longer absorbing it) - definition  
- **Why it exists:** Throttled invocations are rejected work: callers retry or drop it.  
- **First action:** Compare ConcurrentExecutions with reserved and account concurrency; raise the limit or smooth the source.  
- **Source:** https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Best_Practice_Recommended_Alarms_AWS_Services.html

### Lambda function prod-nightly-report: asynchronous events dropped

- **Severity:** ticket  
- **Metric:** `AWS/Lambda` `AsyncEventsDropped` (Sum), Asynchronous events dropped without running (expired, out of retries, no destination).  
- **Fires when:** 0 (any dropped event is lost work) - definition  
- **Why it exists:** Dropped asynchronous events are lost work with no error returned to anyone.  
- **First action:** Find the drop reason (event age, retries exhausted, zero concurrency) and replay from the source if you can.  
- **Source:** https://docs.aws.amazon.com/lambda/latest/dg/monitoring-metrics-types.html

### Lambda function prod-nightly-report: duration close to the timeout

- **Severity:** ticket  
- **Metric:** `AWS/Lambda` `Duration` (p90), Time the function code ran per invocation, in milliseconds; compare with the configured timeout.  
- **Fires when:** 240000 (80% of the 300s timeout in the IaC (your limit answer)) - derived  
- **Why it exists:** Invocations that reach the timeout fail; this fires while they still succeed.  
- **First action:** Check downstream latency (database, HTTP calls); raise the timeout or memory only after finding the slow call.  
- **Source:** https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Best_Practice_Recommended_Alarms_AWS_Services.html

### Lambda function prod-nightly-report: error rate above threshold

- **Severity:** ticket  
- **Metric:** `AWS/Lambda` `Errors` (Sum), Invocations that ended in a function error (unhandled exception, timeout, out of memory).  
- **Fires when:** 1.5 (3x your normal error rate of 0.5%) - derived  
- **Why it exists:** Failed invocations of a worker or job are failed work; nobody else will notice.  
- **First action:** Open the function's log group for the error pattern; check the last deploy and downstream throttling.  
- **Source:** https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Best_Practice_Recommended_Alarms_AWS_Services.html

### EventBridge rule prod-nightly-report: scheduled run missed

- **Severity:** ticket  
- **Metric:** `AWS/Events` `Invocations` (Sum), Times the rule invoked its targets. For a schedule, missing data means a missed run.  
- **Fires when:** 1 (no invocation in one schedule interval) - definition  
- **Why it exists:** Batch work needs an absence alert: a job that never starts raises no error.  
- **First action:** Check the rule is enabled and its target permission; run the job by hand if the window matters.  
- **Source:** https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-monitoring.html

### Lambda function prod-nightly-report: invocations throttled

- **Severity:** ticket  
- **Metric:** `AWS/Lambda` `Throttles` (Sum), Invocation requests rejected because the function hit its concurrency limit.  
- **Fires when:** 1 (throttled in every minute for 5 minutes: retries are no longer absorbing it) - definition  
- **Why it exists:** Throttled invocations are rejected work: callers retry or drop it.  
- **First action:** Compare ConcurrentExecutions with reserved and account concurrency; raise the limit or smooth the source.  
- **Source:** https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Best_Practice_Recommended_Alarms_AWS_Services.html

### Place and track orders: error budget burning 6.0x too fast

- **Severity:** ticket  
- **Signal:** SLO error-budget burn rate (composite of a long and a short window)  
- **Fires when:** 0.6 (error ratio above 0.6% in both the 6h and 30m windows spends 5% of a 30-day budget in 6 hours for a 99.9% SLO) - derived  
- **Why it exists:** Users of 'Place and track orders' are getting errors fast enough to exhaust the error budget.  
- **First action:** Check the latest deploy first and roll back if it correlates; then follow the failing dependency on the dashboard's top row.  
- **Source:** https://sre.google/workbook/alerting-on-slos/

### prod-orders-dlq: messages in the dead-letter queue

- **Severity:** ticket  
- **Metric:** `AWS/SQS` `ApproximateNumberOfMessagesVisible` (Maximum), Messages waiting to be received. Backlog depth.  
- **Fires when:** 0 (any message in the dead-letter queue) - definition  
- **Why it exists:** Each message here is work that failed every retry.  
- **First action:** Read one message, fix the cause, then redrive the DLQ to the source queue.  
- **Source:** https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-available-cloudwatch-metrics.html

### prod-orders-dlq: messages close to expiring

- **Severity:** ticket  
- **Metric:** `AWS/SQS` `ApproximateAgeOfOldestMessage` (Maximum), Age of the oldest message waiting in the queue, in seconds. How stale the work is.  
- **Fires when:** 967680 (80% of the 1209600s retention period in the IaC (messages are deleted after it)) - derived  
- **Why it exists:** Messages are about to be deleted by SQS unread. On a dead-letter queue this is the last chance to redrive them.  
- **First action:** Redrive or process the oldest messages now; if this is a DLQ, copy them out before they expire.  
- **Source:** https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-available-cloudwatch-metrics.html

### prod-orders-queue: messages close to expiring

- **Severity:** ticket  
- **Metric:** `AWS/SQS` `ApproximateAgeOfOldestMessage` (Maximum), Age of the oldest message waiting in the queue, in seconds. How stale the work is.  
- **Fires when:** 276480 (80% of the 345600s retention period in the IaC (messages are deleted after it)) - derived  
- **Why it exists:** Messages are about to be deleted by SQS unread. On a dead-letter queue this is the last chance to redrive them.  
- **First action:** Redrive or process the oldest messages now; if this is a DLQ, copy them out before they expire.  
- **Source:** https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-available-cloudwatch-metrics.html

## Suggested custom metrics (not created)

- **dependency_errors_stripe** for Stripe: Stripe is outside your IaC; its failures look like your errors. How to emit: EMF from the calling code: count of failed calls and call latency, dimension Dependency. Cost: low.
- **business_outcome_count** for prod-fulfil-order: A successful invocation is not a successful job. How to emit: EMF: count of jobs completed and failed by outcome, dimension Outcome. Cost: low.
- **business_outcome_count** for prod-nightly-report: A successful invocation is not a successful job. How to emit: EMF: count of jobs completed and failed by outcome, dimension Outcome. Cost: low.

