---
type: Runbook
title: "Runbook: consumer lag or DLQ growth"
description: "Kafka consumer lag on payments or refunds topics, or messages arriving in refunds.v1.dlq: find poison messages, fix, and replay safely."
status: stable
---

# Runbook: consumer lag or DLQ growth

## Symptoms

- Alert `kafka_consumer_lag > 10000` for group `refund-service.worker`.
- Alert `dlq_messages_total{topic="refunds.v1.dlq"} > 0`.
- Refunds stuck in `PENDING` for more than 15 minutes.

## Triage

1. Lag on one partition only: likely a poison message or a slow PSP call
   holding the partition. Lag on all partitions: PSP outage or DB saturation.
2. Read DLQ headers `x-error`, `x-attempts`, `x-source-partition`,
   `x-source-offset` to see why records were dead-lettered.
3. Check PSP status page and `psp_request_duration_seconds` p99.
4. Check the consumer is committing offsets (`kafka_consumer_committed_offset`
   increasing).

## Fix

- Poison message (schema violation, unknown `event_type`): fix the consumer or
  the producer, deploy, then replay from the DLQ.
- PSP outage: do nothing destructive. Records retry and then dead-letter; replay
  after the PSP recovers.
- Replay with `dlq-replay --topic refunds.v1.dlq --to refunds.v1 --since <ts>`.
  Replay is safe because consumers deduplicate by `event_id`
  ([kafka-event-processing](../platform/patterns/kafka-event-processing.md)).
- Never reset the consumer group offset to an earlier position on a production
  group without a dedupe check; it re-runs PSP calls.
