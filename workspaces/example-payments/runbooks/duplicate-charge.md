---
type: Runbook
title: "Runbook: duplicate charge or duplicate refund"
description: "Triage and fix when a payer is charged or refunded twice: check idempotency keys, PSP idempotency, and consumer deduplication."
status: stable
---

# Runbook: duplicate charge or duplicate refund

## Symptoms

- Merchant or payer reports two charges or two refunds for one order.
- Ledger reconciliation alert `psp_vs_ledger_mismatch` for a `payment_id`.
- Two `refunds` rows with the same `payment_id`, amount and creation time
  within a few seconds.

## Triage

1. Find the rows: `SELECT * FROM refunds WHERE payment_id = $1 ORDER BY created_at;`
2. Compare request IDs in logs. Same `Idempotency-Key` on both requests means
   the key check failed; different keys mean the client retried without reusing
   the key (client bug, not ours).
3. Check `psp_reference`. Two different PSP references means the PSP call was
   made twice; verify the worker sent `Idempotency-Key: {refund_id}`.
4. Check `processed_events` for the `refund.requested` `event_id`. A missing row
   with two PSP calls means the consumer processed a redelivery without dedupe.

## Fix

- Refund the duplicate from the PSP dashboard and record a manual ledger entry
  with reason `duplicate_correction`. Never delete payment or refund rows.
- Root-cause fixes:
  - key check outside the transaction → follow
    [idempotency-key](../platform/contracts/idempotency-key.md);
  - consumer without dedupe → follow
    [kafka-event-processing](../platform/patterns/kafka-event-processing.md).

## Escalation

Duplicate amount above 10,000 USD equivalent: page the payments on-call lead
and finance operations.
