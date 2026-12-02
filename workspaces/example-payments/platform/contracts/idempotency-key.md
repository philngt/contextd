---
type: Contract
title: "Contract: idempotency-key"
description: "Every money-moving write (payments, refunds, payouts) requires an Idempotency-Key; retries return the stored first response and key reuse with a different body is rejected."
status: stable
---

# Contract: idempotency-key

## Rule

Every HTTP endpoint that creates or moves money (`POST /payments`,
`POST /payments/{id}/refunds`, `POST /payouts`) MUST require an
`Idempotency-Key` request header.

| Case | Required behaviour |
|------|--------------------|
| Header missing | `400` with error code `idempotency_key_required` |
| Key not seen before | Process the request, store the response with the key |
| Same key, same request body hash | Return the stored status code and body; do not call the PSP again |
| Same key, different request body hash | `409` with error code `idempotency_key_reused` |
| Same key while the first request is still running | `409` with error code `request_in_progress` |

## Storage

- Table `idempotency_keys(merchant_id, key, request_hash, status_code, response_body, created_at)`.
- Primary key is `(merchant_id, key)`. Keys are scoped per merchant, never global.
- `request_hash` is SHA-256 over the canonical JSON body.
- The key row is written in the **same database transaction** as the business
  row (payment or refund) and the outbox row. See
  [transactional-outbox](../patterns/transactional-outbox.md).
- Retention: 7 days. A key older than 7 days is treated as new.

## Validator behaviour

| Violation | Action |
|-----------|--------|
| Money-moving endpoint without `Idempotency-Key` handling | Reject in review |
| Key lookup outside the business transaction | Reject in review |
| PSP called before the key row is reserved | Reject in review |
| Keys stored in a cache only (no database row) | Reject in review |

## Related

- Error codes use [api-error-shape](api-error-shape.md).
- Consumers deduplicate events separately by `event_id`; see
  [payment-events](payment-events.md).
