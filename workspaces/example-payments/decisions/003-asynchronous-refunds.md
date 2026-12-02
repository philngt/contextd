---
type: Decision
title: "ADR-003: Process refunds asynchronously"
description: "Refund requests return 202 with a PENDING refund and are executed by a Kafka consumer, because PSP refund calls are slow and must be retried safely."
status: stable
---

# ADR-003: Process refunds asynchronously

## Status

Accepted (example).

## Context

PSP refund calls take 2–15 seconds and fail transiently about 1% of the time.
Synchronous refunds held HTTP connections open, and client retries after
timeouts created duplicate refunds before idempotency keys existed.

## Decision

`POST /payments/{id}/refunds` validates and records the refund as `PENDING`,
emits `refund.requested` through the outbox, and returns `202`. A refund worker
consumes `refunds.v1`, calls the PSP with `refund_id` as the PSP idempotency
key, and moves the refund to `SUCCEEDED` or `FAILED`. The state machine is in
[refund workflow](../domains/refunds/workflow.md).

## Consequences

- Merchants learn the final status by webhook or by polling `GET /refunds/{id}`.
- The remaining refundable amount counts `PENDING` refunds, so a pending refund
  blocks over-refunding.
- Worker retries are safe because the PSP call is idempotent on `refund_id`.
