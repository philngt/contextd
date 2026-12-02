# Patterns Index — example-payments

Quick lookup table for AI agents. Find the pattern or contract, follow the
link, read it before generating code.

> Paths are relative to this file (workspace root). Example workspace: the
> company and rules are fictional.

## Platform Patterns

| Pattern | When to Use | Path |
|---------|-------------|------|
| `auth-middleware` | Every payments endpoint: authenticate the API key, take `merchant_id` only from the key, scope every query, `404` for other merchants' resources. | [platform/patterns/auth-middleware.md](platform/patterns/auth-middleware.md) |
| `kafka-event-processing` | Consuming `payments.v1` / `refunds.v1`: dedupe by `event_id`, manual offset commit after DB commit, 5 retries then DLQ. | [platform/patterns/kafka-event-processing.md](platform/patterns/kafka-event-processing.md) |
| `rest-api` | Building or changing payments REST endpoints: naming, merchant scoping, validation order, `202` for async refunds, cursor pagination. | [platform/patterns/rest-api.md](platform/patterns/rest-api.md) |
| `transactional-outbox` | Emitting any payment or refund event: outbox row in the business transaction, relay to Kafka. | [platform/patterns/transactional-outbox.md](platform/patterns/transactional-outbox.md) |

## Contracts

| Contract | What It Governs | Path |
|----------|----------------|------|
| `api-error-shape` | Error envelope `{error: {code, message, request_id}}` and status mapping; no internal details leak. | [platform/contracts/api-error-shape.md](platform/contracts/api-error-shape.md) |
| `idempotency-key` | Required `Idempotency-Key` on money-moving writes; replay, reuse (`409`), storage in the business transaction. | [platform/contracts/idempotency-key.md](platform/contracts/idempotency-key.md) |
| `money-amount` | Integer `amount_minor` + ISO 4217 `currency`; no floating point; split rounding. | [platform/contracts/money-amount.md](platform/contracts/money-amount.md) |
| `payment-events` | Kafka topics, event envelope with `event_id`, `payment_id` key, backward-compatible evolution. | [platform/contracts/payment-events.md](platform/contracts/payment-events.md) |
