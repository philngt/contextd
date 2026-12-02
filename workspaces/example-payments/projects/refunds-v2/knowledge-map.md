# Knowledge Map: refunds-v2

## Purpose

Rebuild of the refund API on top of asynchronous processing, idempotency keys
and integer money amounts. Adds partial refunds.

## Primary Docs

- Service: [services/refund-service.md](services/refund-service.md)
- Domain rules: [../../domains/refunds/workflow.md](../../domains/refunds/workflow.md)
- Requirement: [../../requirements/partial-refunds.md](../../requirements/partial-refunds.md)
- Contracts: [idempotency-key](../../platform/contracts/idempotency-key.md),
  [money-amount](../../platform/contracts/money-amount.md),
  [api-error-shape](../../platform/contracts/api-error-shape.md),
  [payment-events](../../platform/contracts/payment-events.md)
- Patterns: [rest-api](../../platform/patterns/rest-api.md),
  [transactional-outbox](../../platform/patterns/transactional-outbox.md),
  [kafka-event-processing](../../platform/patterns/kafka-event-processing.md)

## Context Expectations

- Refund endpoint tasks should retrieve the idempotency, money and error-shape
  contracts plus the rest-api pattern.
- Refund worker and consumer tasks should retrieve kafka-event-processing and
  payment-events.
- Duplicate refund or charge incidents should retrieve the duplicate-charge runbook.
