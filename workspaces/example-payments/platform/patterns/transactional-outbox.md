---
type: Pattern
title: "Pattern: transactional-outbox"
description: "Publish payment and refund events reliably by writing an outbox row in the same database transaction as the state change; a relay ships rows to Kafka."
status: stable
---

# Pattern: transactional-outbox

## When to use

Whenever a state change must produce a Kafka event (payment captured, refund
succeeded). Writing to the database and to Kafka separately loses or invents
events when one of the two fails.

## Flow

```text
request handler / consumer
  BEGIN
    UPDATE refunds SET status = 'SUCCEEDED' ...
    INSERT INTO idempotency_keys ...            (HTTP writes only)
    INSERT INTO outbox(id, topic, key, payload, created_at)
  COMMIT

outbox relay (separate worker, every 200 ms)
  SELECT ... FROM outbox WHERE published_at IS NULL ORDER BY id LIMIT 500 FOR UPDATE SKIP LOCKED
  produce to Kafka (acks=all, enable.idempotence=true), key = payment_id
  UPDATE outbox SET published_at = now() WHERE id IN (...)
```

## Rules

- The outbox insert is in the **same transaction** as the state change.
- `outbox.key` is the `payment_id`; `payload` is the full event envelope from
  [payment-events](../contracts/payment-events.md), including `event_id`.
- The relay may publish a row twice (crash between produce and update).
  Consumers handle that by deduplicating on `event_id`; see
  [kafka-event-processing](kafka-event-processing.md).
- Published rows are deleted after 3 days by a cleanup job.

## Anti-patterns

- `kafkaTemplate.send(...)` inside a `@Transactional` method.
- Publishing after commit in an `afterCommit` hook: the process can die between
  commit and send.

## Related

- Decision: [ADR-001 use a transactional outbox](../../decisions/001-use-transactional-outbox.md)
