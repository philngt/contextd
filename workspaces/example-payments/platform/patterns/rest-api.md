---
type: Pattern
title: "Pattern: rest-api"
description: "Conventions for payments REST endpoints: resource naming, merchant scoping, validation order, idempotent writes, pagination, and error responses."
status: stable
---

# Pattern: rest-api

## Resource naming

- Plural nouns, nested only one level: `POST /payments/{payment_id}/refunds`,
  `GET /refunds/{refund_id}`.
- IDs are prefixed strings (`pay_`, `rf_`), never database integers.
- JSON fields are `snake_case`; money fields follow
  [money-amount](../contracts/money-amount.md).

## Request handling order

1. Authenticate and resolve `merchant_id` from the API key. Every query filters
   by `merchant_id`; a resource of another merchant returns `404`, not `403`.
2. Validate the body (types, required fields, `amount_minor > 0`).
3. For money-moving writes, reserve the idempotency key
   ([idempotency-key](../contracts/idempotency-key.md)).
4. Load the aggregate with `SELECT ... FOR UPDATE` and check business rules.
5. Write the state change and the outbox row in one transaction
   ([transactional-outbox](transactional-outbox.md)).
6. Call the PSP only for synchronous flows; refunds are asynchronous (return
   `202` with the refund in `PENDING`).

## Responses

- `201` for created resources with the full resource body, `202` for accepted
  asynchronous work, `200` for reads.
- Errors use [api-error-shape](../contracts/api-error-shape.md).
- List endpoints use cursor pagination: `?limit=50&starting_after=rf_...`,
  maximum `limit` 100.

## Pitfalls

- Validating business rules before locking the payment row: two concurrent
  partial refunds can both pass the remaining-amount check.
- Returning `500` for PSP failures instead of `502 psp_error`.
