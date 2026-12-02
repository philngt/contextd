---
type: Decision
title: "ADR-002: Represent money as integer minor units"
description: "All amounts are integers in the currency's minor unit with an explicit ISO 4217 currency, after floating-point rounding errors caused refund mismatches."
status: stable
---

# ADR-002: Represent money as integer minor units

## Status

Accepted (example).

## Context

The first refund API accepted `"amount": 10.1` as a JSON number. Java parsed it
as `double`; 3 × 10.1 summed to 30.299999999999997 and the remaining-amount
check rejected a valid final partial refund. Some merchants also sent major
units for JPY, which has no minor unit.

## Decision

Amounts are `amount_minor` integers plus a `currency` code in APIs, events and
storage. The rules are in [money-amount](../platform/contracts/money-amount.md).

## Consequences

- No floating point in money paths; arithmetic is exact.
- Clients must convert for display using the currency's exponent.
- Public API v1 fields `amount` (decimal) are deprecated; v2 uses
  `amount_minor` only.
