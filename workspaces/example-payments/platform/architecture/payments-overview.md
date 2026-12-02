---
type: Reference
title: "Architecture: payments platform overview"
description: "Services, data ownership and event flow of the fictional Acme Pay payments platform: payments-service, refund-service, outbox relay, Kafka topics, PSP."
status: stable
---

# Architecture: payments platform overview

## Services

| Service | Owns | Talks to |
|---------|------|----------|
| payments-service | `payments`, `idempotency_keys`, `outbox` (payments DB) | PSP (authorize, capture), Kafka `payments.v1` |
| refund-service | `refunds`, `processed_events`, `outbox` (refunds DB) | payments-service REST (read), PSP (refund), Kafka `refunds.v1` |
| ledger-service | double-entry ledger | consumes `payments.v1`, `refunds.v1` |
| outbox relay | — | each service DB → Kafka |

Each service owns its database. No service reads another service's tables.

## Refund flow

```text
merchant ──POST /payments/{id}/refunds──▶ refund-service
   refund-service: lock payment snapshot, check remaining amount,
                   insert refund (PENDING) + outbox(refund.requested), 202
outbox relay ──refund.requested──▶ refunds.v1
refund worker (consumer) ──PSP refund (idempotency key = refund_id)──▶ PSP
   on success: refund SUCCEEDED + outbox(refund.succeeded)
ledger-service ◀──refund.succeeded── refunds.v1
```

## Key decisions

- [ADR-001 transactional outbox](../../decisions/001-use-transactional-outbox.md)
- [ADR-002 amounts in minor units](../../decisions/002-amounts-in-minor-units.md)
- [ADR-003 asynchronous refunds](../../decisions/003-asynchronous-refunds.md)
