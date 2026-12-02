---
type: Requirement
title: "Requirement: partial refunds"
description: "Merchants can refund part of a captured payment several times, up to the captured amount, with clear errors and webhook notifications."
status: stable
---

# Requirement: partial refunds

## Problem

Merchants can only refund a payment in full. Support tickets show 38% of
refund requests are for one item in a multi-item order, which today requires
a full refund and a new charge.

## User stories

- As a merchant, I can refund part of a captured payment so a returned item is
  refunded without touching the rest of the order.
- As a merchant, I can issue several partial refunds on one payment until the
  captured amount is used up.
- As a merchant, I receive a webhook when each refund succeeds or fails.

## Acceptance criteria

1. `POST /payments/{id}/refunds` accepts `amount_minor` lower than the
   remaining refundable amount and returns `202` with status `PENDING`.
2. A refund larger than the remaining amount (counting `PENDING` refunds)
   returns `422 refund_exceeds_captured_amount`.
3. Two concurrent refunds whose sum exceeds the remaining amount: exactly one
   succeeds, the other gets `422`.
4. Retrying a request with the same `Idempotency-Key` returns the original
   response and creates no new refund.
5. After the last partial refund succeeds, the payment status becomes `REFUNDED`.
6. Webhooks `refund.succeeded` / `refund.failed` are sent for every refund.

## Out of scope

- Refunding to a different payment method.
- Cancelling a pending refund.

## References

- [refund workflow](../domains/refunds/workflow.md)
- [idempotency-key](../platform/contracts/idempotency-key.md)
