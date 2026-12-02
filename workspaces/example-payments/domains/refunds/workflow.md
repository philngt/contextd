---
type: Domain
title: "Domain: refund workflow"
description: "Refund state machine and business rules: PENDING to SUCCEEDED or FAILED, remaining refundable amount, partial refunds, and refund windows."
status: stable
---

# Domain: refund workflow

## States

```text
            ┌──────────── PSP success ───────────▶ SUCCEEDED
PENDING ────┤
            └── PSP hard decline / 5 retries ───▶ FAILED
```

- `PENDING`: recorded, `refund.requested` emitted, PSP not yet confirmed.
- `SUCCEEDED` and `FAILED` are terminal. A refund never leaves a terminal state.
- There is no `CANCELLED`: a merchant cannot cancel a pending refund.

## Business rules

| Rule | Error code |
|------|-----------|
| Payment must be `CAPTURED` or `PARTIALLY_REFUNDED` | `payment_not_refundable` (409) |
| `amount_minor` > 0 and same currency as the payment | `invalid_request` (400), `currency_mismatch` (422) |
| `amount_minor` ≤ captured − (SUCCEEDED + PENDING refunds) | `refund_exceeds_captured_amount` (422) |
| Refund requested within 180 days of capture | `refund_window_expired` (422) |
| At most 20 refunds per payment | `too_many_refunds` (422) |

The remaining-amount check runs while holding a row lock on the payment
snapshot (`SELECT ... FOR UPDATE`), so two concurrent partial refunds cannot
both pass.

## Payment status after refunds

- Sum of `SUCCEEDED` refunds equals captured amount → payment `REFUNDED`.
- Otherwise, any `SUCCEEDED` refund → payment `PARTIALLY_REFUNDED`.
- `FAILED` refunds do not change the payment status and free their amount.

## Related

- Decision: [ADR-003 asynchronous refunds](../../decisions/003-asynchronous-refunds.md)
- Requirement: [partial refunds](../../requirements/partial-refunds.md)
