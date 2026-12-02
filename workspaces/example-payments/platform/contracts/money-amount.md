---
type: Contract
title: "Contract: money-amount"
description: "Money is an integer amount in minor units plus an ISO 4217 currency; no floating point anywhere in APIs, events, or storage."
status: stable
---

# Contract: money-amount

## Rule

Every money value in APIs, Kafka events and database columns is a pair:

```json
{ "amount_minor": 1250, "currency": "USD" }
```

- `amount_minor` is a non-negative integer in the currency's smallest unit
  (1250 = 12.50 USD; JPY has no minor unit, so 1250 = 1250 JPY).
- `currency` is an uppercase ISO 4217 code.
- Database columns: `amount_minor BIGINT NOT NULL`, `currency CHAR(3) NOT NULL`.
- Java: `long` or `BigDecimal` with scale 0 in minor units. Never `double` or `float`.

## Arithmetic

- Never add or compare amounts with different currencies; fail with
  `currency_mismatch`.
- Splitting (fees, partial refunds) rounds half-even, and the remainder goes to
  the first split so parts always sum to the original amount.
- Conversion between currencies happens only in the FX service, never inline.

## Validator behaviour

| Violation | Action |
|-----------|--------|
| `double`/`float` type for an amount | Reject in review |
| Decimal string or major-unit number in a public API (`"12.50"`, `12.5`) | Reject in review |
| Amount without a currency next to it | Reject in review |
| Sum of split parts not equal to the original | Reject in review |

## Related

- Decision: [ADR-002 amounts in minor units](../../decisions/002-amounts-in-minor-units.md).
