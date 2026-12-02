---
type: Contract
title: "Contract: payment-events"
description: "Kafka payment and refund events: topics, envelope with event_id and schema_version, payment_id as message key, backward-compatible evolution."
status: stable
---

# Contract: payment-events

## Topics

| Topic | Producer | Events |
|-------|----------|--------|
| `payments.v1` | payments-service | `payment.captured`, `payment.failed` |
| `refunds.v1` | refund-service | `refund.requested`, `refund.succeeded`, `refund.failed` |
| `refunds.v1.dlq` | refund consumers | Messages that exhausted retries |

## Envelope

```json
{
  "event_id": "evt_01J9Z7B3K2",
  "event_type": "refund.succeeded",
  "schema_version": 2,
  "occurred_at": "2026-11-30T08:15:00Z",
  "payment_id": "pay_01J9Z5",
  "data": { "refund_id": "rf_01J9Z7", "amount_minor": 500, "currency": "USD" }
}
```

- Message **key** is `payment_id`, so every event for one payment lands on one
  partition in order.
- `event_id` is globally unique and is the consumer deduplication key.
- Amounts follow [money-amount](money-amount.md).

## Evolution

- Changes within a topic must be backward compatible: add optional fields only.
  Never remove, rename, or change the type of a field.
- Increment `schema_version` when adding fields; consumers ignore unknown fields.
- A breaking change needs a new topic (`refunds.v2`) and a dual-publish period.

## Publishing

Events are published through the
[transactional-outbox](../patterns/transactional-outbox.md). Publishing
directly to Kafka inside a request handler is not allowed.
