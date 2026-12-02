---
type: Pattern
title: "Pattern: kafka-event-processing"
description: "Idempotent Kafka consumers for payment and refund events: dedupe by event_id, commit offsets after the database commit, bounded retries, then DLQ."
status: stable
---

# Pattern: kafka-event-processing

## When to use

Any service that consumes `payments.v1` or `refunds.v1` (see
[payment-events](../contracts/payment-events.md)). Kafka delivers
at-least-once, so every consumer must tolerate duplicates and redelivery.

## Flow

```text
poll batch (max.poll.records = 100)
  for each record, in partition order:
    BEGIN
      INSERT INTO processed_events(event_id, consumer_group) ON CONFLICT DO NOTHING
      if no row inserted -> duplicate: skip business logic
      else apply business change
    COMMIT
  commit offsets (manual, after the whole batch is committed in the DB)
```

## Rules

- **Deduplicate by `event_id`** in table
  `processed_events(event_id, consumer_group, processed_at)`, primary key
  `(event_id, consumer_group)`, in the same transaction as the business change.
- **Manual offset commit** (`enable.auto.commit=false`), only after the database
  transaction commits. Committing before processing loses messages on crash.
- **Retries**: transient errors (DB timeout, PSP 5xx) retry in-process with
  exponential backoff 200 ms → 3.2 s, at most 5 attempts.
- **Dead letter**: after 5 attempts, or immediately on a non-retryable error
  (schema violation, unknown `event_type`), publish the original record with
  headers `x-error`, `x-attempts`, `x-source-partition`, `x-source-offset` to
  `refunds.v1.dlq`, then commit the offset. Never block a partition forever.
- **Ordering**: do not process records from one partition in parallel; the
  `payment_id` key guarantees per-payment order only within a partition.

## Pitfalls

- Using the Kafka offset as the dedupe key: offsets change after a topic is
  re-created or mirrored; `event_id` does not.
- Calling the PSP from a consumer without an idempotency key: a redelivered
  `refund.requested` would refund twice. Pass `refund_id` as the PSP
  idempotency key.
- Catching all exceptions and committing: hides poison messages instead of
  sending them to the DLQ.

## Related

- Runbook: [consumer-lag-dlq-growth](../../runbooks/consumer-lag-dlq-growth.md)
- Producer side: [transactional-outbox](transactional-outbox.md)
