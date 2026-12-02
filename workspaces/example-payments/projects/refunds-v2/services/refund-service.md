---
type: Service
title: "Service: refund-service"
description: "Refund API and refund worker: endpoints, tables, Kafka topics consumed and produced, and PSP integration for the refunds-v2 project."
status: stable
---

# Service: refund-service

## API

| Method | Path | Result |
|--------|------|--------|
| `POST` | `/payments/{payment_id}/refunds` | `202` refund in `PENDING`; requires `Idempotency-Key` |
| `GET` | `/refunds/{refund_id}` | `200` refund |
| `GET` | `/payments/{payment_id}/refunds` | `200` cursor-paginated list |

## Data

- `refunds(id, merchant_id, payment_id, amount_minor, currency, status, reason, psp_reference, created_at, updated_at)`
- `payment_snapshots(payment_id, merchant_id, captured_minor, currency, captured_at, status)`,
  kept current from `payments.v1` events
- `idempotency_keys`, `processed_events`, `outbox` (see contracts and patterns)

## Kafka

- Consumes `payments.v1` (consumer group `refund-service.snapshots`) to keep
  `payment_snapshots` current.
- Consumes `refunds.v1` `refund.requested` (group `refund-service.worker`) to
  call the PSP.
- Produces `refund.requested`, `refund.succeeded`, `refund.failed` via outbox.

## PSP

- `POST /psp/refunds` with header `Idempotency-Key: {refund_id}`.
- Timeouts: connect 1 s, read 10 s. 5xx and timeouts are retryable; 4xx
  declines mark the refund `FAILED` with `reason = psp_declined`.
